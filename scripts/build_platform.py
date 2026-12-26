"""Build the data files the demo platform reads.

Usage: python scripts/build_platform.py [--no-replays] [--notice "..."]

Writes platform/data/: the map, every run in results/, the input table from the README,
and one recording of simulated vehicles per strategy and traffic level. The platform only
shows what is in these files, so a strategy without runs appears as "no results yet".
"""
import argparse
import csv
import gzip
import json
import re
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import sumolib

import record
from common import NET, RL_TRAINING_LEVELS, ROOT, START_CLOCK

OUT = ROOT / "platform" / "data"
RAW = ROOT / "data" / "raw" / "osm_area_2026-12-23.osm.xml.gz"
RESULTS = ROOT / "results"

JUNCTIONS = {"J1_boulevard": "Boulevard", "J2_church": "Church bridge",
             "J3_elbasan": "Elbasan Street"}
METRICS = ["cars", "car_delay_s", "car_travel_time_s", "buses", "bus_delay_s",
           "mean_queued_veh", "unfinished"]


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


def number(text):
    value = float(text)
    return int(value) if value.is_integer() else value


def read_runs():
    """All runs, one per row. `guess_factor` other than 1 is the sensitivity check."""
    runs = []
    for path in sorted(RESULTS.glob("runs*.csv")):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if float(row.get("guess_factor") or 1) != 1:
                    continue
                runs.append({"strategy": row["strategy"],
                             "bus_priority": int(row["bus_priority"]),
                             "inputs": row.get("inputs") or "provisional",
                             "scale": float(row["scale"]),
                             **{k: number(row[k]) for k in ["seed", *METRICS]}})
    keys = [(r["strategy"], r["bus_priority"], r["scale"], r["seed"]) for r in runs]
    if len(set(keys)) != len(keys):
        raise SystemExit("the same strategy, level and seed appears twice in results/")
    return runs


def input_table():
    """The README table of real and estimated inputs, so both always say the same."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = re.search(r"^## What is real and what is estimated\n(.*?)^## ", text,
                        re.S | re.M)
    if not section:
        raise SystemExit("README.md has no 'What is real and what is estimated' section")
    lines = [ln for ln in section.group(1).splitlines() if ln.startswith("|")]
    clean = [[re.sub(r"[`*]", "", c).strip() for c in ln.strip("|").split("|")] for ln in lines]
    return clean[2:]


def record_case(case):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    with tempfile.TemporaryDirectory() as tmp:
        return record.record(net, Path(tmp), *case)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-replays", action="store_true", help="keep the recordings as they are")
    p.add_argument("--notice", default="", help="extra warning for the top of the page")
    a = p.parse_args()
    (OUT / "replay").mkdir(parents=True, exist_ok=True)
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    runs = read_runs()
    save(OUT / "map.js", "platform.map", network_map(net))

    cases = sorted({(r["strategy"], r["bus_priority"], r["scale"]) for r in runs})
    if not a.no_replays:
        for old in (OUT / "replay").glob("*.js"):
            old.unlink()

        with ProcessPoolExecutor(4) as pool:
            for case, data in zip(cases, pool.map(record_case, cases)):
                name = record.name(*case)
                save(OUT / "replay" / f"{name}.js", "platform.replay", {"name": name, **data})
    save(OUT / "results.js", "platform.results",
         {"runs": runs, "inputs": input_table(), "start_clock": START_CLOCK,
          "rl_training_levels": RL_TRAINING_LEVELS, "notice": a.notice,
          "replays": sorted(f.stem for f in (OUT / "replay").glob("*.js"))})


if __name__ == "__main__":
    main()
