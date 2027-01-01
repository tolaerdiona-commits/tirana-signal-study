"""Build the data files the demo page reads, and the ones its films are made from.

Usage: python scripts/build_platform.py [--no-replays]

Writes platform/data/study.js (averages and differences from results/), teamwork.js (the AI
that works with the sensors, from results/sensors_ai_v2/), game.js (lanes for the game, whose
traffic is invented and is not part of the study), map.js (the roads, for the map of guesses) and one recording of
simulated vehicles per strategy and traffic level. Writes films/data/ (the map and the
buildings) for films/shoot.cjs. The wording on the page is written by hand:
tests/test_platform.py fails when a number in it no longer matches results/.
"""
import argparse
import csv
import gzip
import json
import math
import re
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import sumolib

import record
import report
from common import ENTRIES, NET, ROOT

OUT = ROOT / "platform" / "data"
FILMS = ROOT / "films" / "data"
RAW = ROOT / "data" / "raw" / "osm_area_2026-12-23.osm.xml.gz"
RESULTS = ROOT / "results"

JUNCTIONS = {"J1_boulevard": "Boulevard", "J2_church": "Church bridge",
             "J3_elbasan": "Elbasan Street"}
METRICS = ["all_delay_s", "bus_delay_s", "car_delay_s", "mean_queued_veh"]
COMPARED = ["all_delay_s", "bus_delay_s"]
STOREY = 3.1            # metres per storey, for drawing: ASSUMPTION
UNKNOWN_HEIGHT = 6.5    # metres drawn when the map gives neither height nor storeys: ASSUMPTION


def save(path, call, data):
    """A script file rather than JSON, so the page also opens straight from a folder."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(f"{call}({text});\n", encoding="utf-8")
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


def flat(points):
    return [round(v, 1) for p in points for v in p[:2]]


def surroundings(net):
    """Water, green areas, buildings and other roads near the corridor, for context only."""
    with gzip.open(RAW) as f:
        root = ET.parse(f).getroot()
    x0, y0, x1, y1 = net.getBoundary()
    pad = 160
    at = {n.get("id"): net.convertLonLat2XY(float(n.get("lon")), float(n.get("lat")))
          for n in root.iter("node")}
    layers = {"green": [], "water": [], "river": [], "buildings": [], "roads": []}
    for way in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in way.iter("tag")}
        pts = [at[n.get("ref")] for n in way.iter("nd") if n.get("ref") in at]
        near = any(x0 - pad < x < x1 + pad and y0 - pad < y < y1 + pad for x, y in pts)
        if len(pts) < 2 or not near:
            continue
        if "building" in tags:
            layers["buildings"].append(flat(pts))
        elif tags.get("natural") == "water":
            layers["water"].append(flat(pts))
        elif tags.get("waterway") == "river" and tags.get("tunnel") != "culvert":
            layers["river"].append(flat(pts))
        elif tags.get("leisure") in ("park", "garden") or tags.get("landuse") == "grass":
            layers["green"].append(flat(pts))
        elif tags.get("highway") in ("primary", "secondary", "tertiary", "residential",
                                     "living_street", "unclassified", "pedestrian"):
            layers["roads"].append(flat(pts))
    return layers


def network_map(net):
    lanes = [{"p": flat(lane.getShape()), "bus": int(not lane.allows("passenger"))}
             for edge in net.getEdges() for lane in edge.getLanes()]
    junctions = []
    for tls in net.getTrafficLights():
        ends = [a.getShape()[-1] for a, _, _ in tls.getConnections()]
        junctions.append({"id": tls.getID(), "name": JUNCTIONS[tls.getID()],
                          "at": flat([[sum(v) / len(ends) for v in zip(*ends)]])})
    crossings = [flat(node.getShape()) for node in net.getNodes() if len(node.getShape()) > 2]
    return {"bounds": flat([net.getBoundary()[:2], net.getBoundary()[2:]]), "lanes": lanes,
            "crossings": crossings, "junctions": sorted(junctions, key=lambda j: j["id"]),
            "signals": [flat(lane.getShape()[-2:]) for lane in record.signal_lanes(net)],
            **surroundings(net)}


def city(net):
    """Building outlines with heights, and trees, for the 3D model in the films."""
    with gzip.open(RAW) as f:
        root = ET.parse(f).getroot()
    x0, y0, x1, y1 = net.getBoundary()
    pad = 260
    at, trees, buildings = {}, [], []

    def near(x, y):
        return x0 - pad < x < x1 + pad and y0 - pad < y < y1 + pad

    for n in root.iter("node"):
        x, y = at[n.get("id")] = net.convertLonLat2XY(float(n.get("lon")), float(n.get("lat")))
        if near(x, y) and any((t.get("k"), t.get("v")) == ("natural", "tree") for t in n.iter("tag")):
            trees += flat([(x, y)])
    for way in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in way.iter("tag")}
        pts = [at[n.get("ref")] for n in way.iter("nd") if n.get("ref") in at]
        if "building" in tags and len(pts) >= 4 and any(near(*p) for p in pts):
            buildings.append({"h": height(tags), "p": flat(pts)})
    return {"buildings": buildings, "trees": trees}


def height(tags):
    for key, metres in (("height", 1), ("building:levels", STOREY)):
        found = re.match(r"[\d.]+", tags.get(key, ""))
        if found and float(found.group()) > 0:
            return round(float(found.group()) * metres, 1)
    return UNKNOWN_HEIGHT


def read(name):
    """Rows of a results file. `guess_factor` other than 1 is the sensitivity check."""
    with open(RESULTS / name, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if float(r.get("guess_factor") or 1) == 1]


def label(row):
    return row["strategy"] + ("+bus" if row["bus_priority"] == "1" else "")


def study():
    """Averages, and paired differences from the ordinary timer and from the road sensors."""
    summary = [{"s": label(r), "x": float(r["scale"]), "n": int(r["runs"]),
                "out": int(r["outside_training"]), "locked": int(r["locked_runs"]),
                **{m: float(r[m]) for m in METRICS}} for r in read("summary.csv")]
    diff = [{"s": label(r), "v": "actuated", "x": float(r["scale"]), "m": r["metric"],
             "d": float(r["difference_s"]), "lo": float(r["low_s"]), "hi": float(r["high_s"]),
             "pct": float(r["difference_pct"]), "out": int(r["outside_training"]),
             "locked": int(r["locked_runs"])} for r in read("differences.csv")
            if r["compared_with"] == "actuated" and r["strategy"] != "actuated"
            and r["metric"] in COMPARED and r["bus_priority"] == r["compared_bus_priority"]]
    return {"summary": summary, "diff": diff + against_timer()}


def against_timer():
    """Every other strategy against the untuned timer, by the method of report.py. The
    untuned timer has no bus priority, so strategies with it are compared with it as it is."""
    runs = {}
    for r in read("runs.csv"):
        runs.setdefault((float(r["scale"]), label(r)), {})[r["seed"]] = r
    diff = []
    for (scale, s), a in sorted(runs.items()):
        if s == "fixed":
            continue
        b = runs[scale, "fixed"]
        for m in COMPARED:
            d, low, high = report.interval([float(a[k][m]) - float(b[k][m]) for k in a])
            base = sum(float(r[m]) for r in b.values()) / len(b)
            diff.append({"s": s, "v": "fixed", "x": scale, "m": m, "d": d, "lo": low, "hi": high,
                         "pct": round(100 * d / base, 1),
                         "out": int(any(r["outside_training"] == "1" for r in a.values())),
                         "locked": report.locked(a, b)})
    return diff


def teamwork():
    """Version 2 of the AI that works with the sensors, by level. Its test used 30 other seeds,
    so these averages are kept apart from the ten-seed ones in study()."""
    folder = RESULTS / "sensors_ai_v2"
    with open(folder / "summary.csv", encoding="utf-8") as f:
        summary = list(csv.DictReader(f))
    with open(folder / "differences.csv", encoding="utf-8") as f:
        gaps = {r["scale"]: r for r in csv.DictReader(f)
                if r["strategy"] == "ai_v2" and r["minus"] == "actuated"}
    levels = {}
    for r in summary:
        name = "ai" if r["strategy"] == "ai_v2" else r["strategy"]
        if name in ("fixed", "actuated", "ai"):
            levels.setdefault(r["scale"], {})[name] = {
                "all": float(r["all_delay_s"]), "bus": float(r["bus_delay_s"]),
                "locked": int(r["locked_runs"]),
                "acts": float(r["ended_early"]) + float(r["held"]) > 0}
    return [{"x": float(x), **by, "d": float(gaps[x]["all_delay_s"]),
             "lo": float(gaps[x]["all_delay_s_low"]), "hi": float(gaps[x]["all_delay_s_high"]),
             "ways": {"all": gain(x, "all_delay_s"), "bus": gain(x, "bus_delay_s"),
                      "north": gain(x, "delay_boulevard_north_s")}}
            for x, by in levels.items()]


def gain(scale, metric):
    """What the AI changed against sensors alone, run by run, by the method of report.py."""
    new, old = ({r["seed"]: float(r[metric]) for r in read("sensors_ai_v2/runs.csv")
                 if r["scale"] == scale and r["strategy"] == s} for s in ("ai_v2", "actuated"))
    d, low, high = report.interval([new[k] - old[k] for k in old])
    base = sum(old.values()) / len(old)
    return {"from": round(base, 1), "to": round(sum(new.values()) / len(new), 1),
            "d": d, "lo": low, "hi": high, "pct": round(100 * d / base, 1)}


# Entry roads whose car volumes are published (Syla and Lala 2026); the rest are guesses.
PUBLISHED = {"zhan_dark_east": "Zhan d’Ark", "elbasan_south": "Elbasan Street",
             "bush_north": "G. W. Bush"}
GUESSED = {"bajram_curri_west": "Bajram Curri", "boulevard_south": "Boulevard, south",
           "boulevard_north": "Boulevard, north", "papa_gjon_pali": "Papa Gjon Pali II"}


def roads(net):
    """The modelled roads as lines, for the map of what is known and what is guessed."""
    names = {ENTRIES[k]: (n, int(k in PUBLISHED)) for k, n in {**PUBLISHED, **GUESSED}.items()}
    lines = []
    for edge in net.getEdges():
        if edge.getLength() < 2:
            continue
        line = {"p": flat(edge.getShape()), "bus": int(any(not lane.allows("passenger")
                                                          for lane in edge.getLanes()))}
        name = names.get(edge.getID().split("#")[0])
        if name and edge.getLength() > 20:
            line |= {"name": name[0], "published": name[1]}
        lines.append(line)
    return {"bounds": flat([net.getBoundary()[2:]]), "roads": lines, "junctions": [
        {"at": j["at"], "published": int(j["id"] == "J3_elbasan")} for j in network_map(net)["junctions"]]}


# The game's lanes at the Boulevard: signal link number, and vehicles a minute (invented).
GAME = {"tls": "J1_boulevard", "at": (178, 292), "reach": 150,
        "ring": {0: 2, 1: 5, 2: 6, 3: 4, 22: 2, 23: 5, 24: 6, 25: 4},
        "boulevard": {10: 2, 11: 5, 12: 5, 18: 1, 19: 5, 20: 5, 17: 2}}


def game(net):
    """The path of every lane in the game, in metres, and where its stop line is."""
    inner = sumolib.net.readNet(str(NET), withInternal=True)
    tls = next(t for t in net.getTrafficLights() if t.getID() == GAME["tls"])
    links = {i: (a, b) for a, b, i in tls.getConnections()}
    x0, y0 = GAME["at"]

    def far(p):
        return ((p[0] - x0) ** 2 + (p[1] - y0) ** 2) ** 0.5 > GAME["reach"]

    def join(a, b):
        """Points inside the junction between two connected lanes."""
        via = next(c.getViaLaneID() for c in a.getEdge().getOutgoing()[b.getEdge()]
                   if c.getFromLane() == a and c.getToLane() == b)
        points = []
        while via:
            lane = inner.getLane(via)
            points += [p[:2] for p in lane.getShape()]
            via = next((c.getViaLaneID() for c in lane.getOutgoing()), "")
        return points

    def straightest(lane, options, forward):
        def turn(other):
            a, b = (lane, other) if forward else (other, lane)
            (ax, ay), (bx, by) = a.getShape()[-2][:2], a.getShape()[-1][:2]
            (cx, cy), (dx, dy) = b.getShape()[0][:2], b.getShape()[1][:2]
            u, v = (bx - ax, by - ay), (dx - cx, dy - cy)
            return -(u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v))
        return min(options, key=turn, default=None)

    order = {lane.getID(): i for i, lane in enumerate(record.signal_lanes(net))}
    routes = []
    for side in ("ring", "boulevard"):
        for link, rate in GAME[side].items():
            start, lane = links[link]
            before = [p[:2] for p in start.getShape()]
            first = start
            while not far(before[0]):
                came = [c.getFromLane() for e in first.getEdge().getIncoming().values()
                        for c in e if c.getToLane() == first]
                back = straightest(first, came, False)
                if back is None:
                    break
                before = [p[:2] for p in back.getShape()] + join(back, first) + before
                first = back
            after = join(start, lane) + [p[:2] for p in lane.getShape()]
            while not far(after[-1]):
                ahead = straightest(lane, [c.getToLane() for c in lane.getOutgoing()], True)
                if ahead is None:
                    break
                after += join(lane, ahead) + [p[:2] for p in ahead.getShape()]
                lane = ahead
            while len(before) > 2 and far(before[1]):
                before = before[1:]
            routes.append({"side": side, "rate": rate, "from": order[start.getID()],
                           "to": lane.getID(), "before": flat(before), "after": flat(after)})
    return {"routes": routes, "bars": {
        side: sorted({order[a.getID()] for a, _, i in tls.getConnections()
                      if (i in GAME["ring"] or i in (4, 5, 26, 27)) == (side == "ring")})
        for side in ("ring", "boulevard")}}


def cases():
    """Every strategy, bus priority and level that has results."""
    return sorted({(r["strategy"], int(r["bus_priority"]), float(r["scale"]))
                   for r in read("summary.csv")})


def record_case(case):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    with tempfile.TemporaryDirectory() as tmp:
        return record.record(net, Path(tmp), *case)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-replays", action="store_true", help="keep the recordings as they are")
    a = p.parse_args()
    (OUT / "replay").mkdir(parents=True, exist_ok=True)
    FILMS.mkdir(parents=True, exist_ok=True)
    save(OUT / "study.js", "platform.study", study())
    save(OUT / "teamwork.js", "platform.teamwork", teamwork())
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    save(OUT / "game.js", "platform.game", game(net))
    save(OUT / "map.js", "platform.map", roads(net))
    save(FILMS / "map.js", "platform.map", network_map(net))
    save(FILMS / "city.js", "platform.city", city(net))
    if a.no_replays:
        return
    for old in (OUT / "replay").glob("*.js"):
        old.unlink()
    todo = cases()
    with ProcessPoolExecutor(4) as pool:
        for case, data in zip(todo, pool.map(record_case, todo)):
            name = record.name(*case)
            save(OUT / "replay" / f"{name}.js", "platform.replay", {"name": name, **data})


if __name__ == "__main__":
    main()
