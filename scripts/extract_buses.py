"""Extract scheduled buses crossing the corridor from the municipality's GTFS feed.

Usage: python scripts/extract_buses.py path/to/gtfs.zip
Writes data/inputs/buses.csv and data/inputs/bus_stops.csv.
"""
import csv
import io
import sys
import zipfile
from collections import defaultdict

import sumolib

from common import INPUTS, NET, find_edge

SERVICE_DATE = "20270113"  # a normal Wednesday; the feed says 2027 services start 1 January

# (line, headsign) -> (entry way, exit way). Found by matching GTFS shapes to the network.
_ELB_N = ("458516460", "727918248")
_ELB_S = ("229347201", "256334740")
_BLV_N = ("458516557", "458516562")
_EAST_BUSH = ("514198843", "727918248")
_BUSH_EAST = ("229347201", "245454178")
PATHS = {
    ("16A", "Gjykata"): ("514198843", "458516472"),
    ("16B", "Sabaudin Gabrani"): ("458516470", "245454178"),
    ("13A", "Muzeu Kombëtar A"): ("1198776207", "37233867"),
    ("13B", "9 Katëshet A"): _BLV_N,
    ("2", "Shkencat e Natyrës"): _BLV_N,
    ("2", "TEG"): ("458516470", "37233867"),
    ("5A", "Autotraktorët"): ("1198776207", "245454178"),
    ("5A", "9 Katëshet B"): _EAST_BUSH,
    ("10A", "Dollari B"): _EAST_BUSH,
    ("10C", "Dhora Leka"): _EAST_BUSH,
    ("10A", "Depo Ujit B"): _BUSH_EAST,
    ("10B", "Çollakët"): _BUSH_EAST,
    ("10C", "Shkozë"): _BUSH_EAST,
    ("10B", "Dollari B"): _ELB_N,  # approximation: really enters from a side street
    ("8A", "9 Katëshet B"): _ELB_N,
    ("8B", "9 Katëshet B"): _ELB_N,
    ("8C", "9 Katëshet B"): _ELB_N,
    ("9A", "Uzina Dinamo"): _ELB_N,
    ("9B", "Uzina Dinamo"): _ELB_N,
    ("8A", "Terminali Juglindor"): _ELB_S,
    ("8B", "Sanatorium"): _ELB_S,
    ("8C", "Sauk i Vjeter"): _ELB_S,
    ("9A", "Depo Ujit A"): _ELB_S,
    ("9B", "Binak Alia"): _ELB_S,
}


# Lines whose only nearby stop is just outside the network: use the time there instead.
UPSTREAM_STOP = "61"  # ATSH, on Zhan d'Ark before the corridor


def seconds(hms):
    h, m, s = map(int, hms.split(":"))
    return h * 3600 + m * 60 + s


def main(feed):
    archive = zipfile.ZipFile(feed)

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(archive.open(f"{name}.txt"), "utf-8-sig"))

    services = {c["service_id"] for c in rows("calendar")
                if c["wednesday"] == "1" and c["start_date"] <= SERVICE_DATE <= c["end_date"]}
    for c in rows("calendar_dates"):
        if c["date"] == SERVICE_DATE:
            (services.add if c["exception_type"] == "1" else services.discard)(c["service_id"])
    line = {r["route_id"]: r["route_short_name"] for r in rows("routes")}
    trips = {t["trip_id"]: (line[t["route_id"]], t["trip_headsign"])
             for t in rows("trips") if t["service_id"] in services}
    trips = {k: v for k, v in trips.items() if v in PATHS}
    stops = {s["stop_id"]: s for s in rows("stops")}
    calls = defaultdict(list)
    for s in rows("stop_times"):
        if s["trip_id"] in trips:
            calls[s["trip_id"]].append((int(s["stop_sequence"]), s["stop_id"], s["departure_time"]))

    net = sumolib.net.readNet(str(NET))
    route_of, placed, out = {}, {}, []
    for key, (a, b) in PATHS.items():
        path, _ = net.getShortestPath(net.getEdge(find_edge(net, a)),
                                      net.getEdge(find_edge(net, b)), vClass="bus")
        route_of[key] = [e for e in path if not e.getID().startswith(":")]

    for trip, key in trips.items():
        entry = next((seconds(t) for _, stop, t in calls[trip]
                      if stop == UPSTREAM_STOP and PATHS[key] == _EAST_BUSH), None)
        used = []
        for _, stop, time in sorted(calls[trip]):
            hit = placed.get((stop, key)) or place(net, stops[stop], route_of[key])
            placed[(stop, key)] = hit or "none"
            if hit and hit != "none":
                entry = entry if entry is not None else seconds(time)
                used.append(stop)
        if entry is None or not 7 * 3600 <= entry < 9 * 3600:
            continue
        out.append([entry, key[0], key[1], *PATHS[key], " ".join(used)])
    out.sort()
    with open(INPUTS / "buses.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "line", "headsign", "from_way", "to_way", "stops"])
        w.writerows(out)
    positions = {(s, *h): stops[s]["stop_name"] for (s, _), h in placed.items() if h != "none"}
    with open(INPUTS / "bus_stops.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stop_id", "edge", "position_m", "name"])
        w.writerows([*k, n] for k, n in sorted(positions.items()))
    print(f"{len(out)} buses 07:00-09:00, {len(positions)} stops")


def place(net, stop, route):
    """Edge and position of a stop on a route, if it lies within 25 m of it."""
    p = net.convertLonLat2XY(float(stop["stop_lon"]), float(stop["stop_lat"]))
    best = None
    for e in route:
        if e.getLength() < 45:
            continue
        pos, dist = e.getClosestLanePosDist(p)[1:]
        if dist < 25 and 1 < pos < e.getLength() - 1 and (best is None or dist < best[0]):
            best = (dist, e.getID(), round(min(max(pos, 28), e.getLength() - 5), 1))
    return best and best[1:]


if __name__ == "__main__":
    main(sys.argv[1])
