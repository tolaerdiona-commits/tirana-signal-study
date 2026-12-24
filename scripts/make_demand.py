"""Turn the input tables into SUMO vehicles for one demand level and one seed.

Every car's departure time, route and speed preference is fixed here, so all signal
strategies face exactly the same vehicles.
"""
import csv
from xml.sax.saxutils import quoteattr

import numpy as np
import sumolib

from common import DEMAND_END, ENTRIES, EXITS, INPUTS, NET, START_CLOCK, find_edge

BUS_DWELL = 20  # seconds per stop: ESTIMATE

VEHICLE_TYPES = """  <vType id="car" vClass="passenger" length="4.5" sigma="0.5"/>
  <vType id="bus" vClass="bus" length="12" accel="1.2" decel="4" sigma="0.5"/>
"""


def read(name):
    with open(INPUTS / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def routes(net):
    def path(a, b, kind):
        edges, _ = net.getShortestPath(net.getEdge(find_edge(net, a)),
                                       net.getEdge(find_edge(net, b)), vClass=kind)
        if not edges:
            raise ValueError(f"no {kind} route from {a} to {b}")
        return [e.getID() for e in edges if not e.getID().startswith(":")]
    return path


def car_flows(net, guess_factor=1.0):
    """List of (route edges, vehicles per hour) at 100% demand.

    `guess_factor` scales only the entries whose volume is a guess (sensitivity check).
    """
    path = routes(net)
    flows = []
    for row in read("car_demand_provisional.csv"):
        volume = float(row["veh_per_hour"]) * (guess_factor if row["source"] == "guess" else 1)
        shares = {k[3:]: float(v) for k, v in row.items() if k.startswith("to_")}
        if abs(sum(shares.values()) - 1) > 1e-6:
            raise ValueError(f"shares for {row['entry']} sum to {sum(shares.values())}")
        for target, share in shares.items():
            if share:
                flows.append((path(ENTRIES[row["entry"]], EXITS[target], "passenger"),
                              share * volume))
    return flows


def write(target, scale, seed, guess_factor=1.0):
    net = sumolib.net.readNet(str(NET))
    rng = np.random.default_rng(seed)
    vehicles = []
    for i, (edges, per_hour) in enumerate(car_flows(net, guess_factor)):
        n = rng.poisson(per_hour * scale * DEMAND_END / 3600)
        speeds = np.clip(rng.normal(1.0, 0.1, n), 0.7, 1.3)
        for k, (t, s) in enumerate(zip(np.sort(rng.uniform(0, DEMAND_END, n)), speeds)):
            vehicles.append((t, f'  <vehicle id="car{i}.{k}" type="car" depart="{t:.1f}" '
                             f'departLane="best" departSpeed="max" speedFactor="{s:.3f}">'
                             f'<route edges="{" ".join(edges)}"/></vehicle>\n'))
    stops = {(s["stop_id"], s["edge"]): s for s in read("bus_stops.csv")}
    path = routes(net)
    for k, bus in enumerate(read("buses.csv")):
        t = int(bus["time_s"]) - START_CLOCK
        if not 0 <= t < DEMAND_END:
            continue
        edges = path(bus["from_way"], bus["to_way"], "bus")
        calls = "".join(
            f'<stop busStop="{s}@{e}" duration="{BUS_DWELL}"/>'
            for s in bus["stops"].split() for e in edges if (s, e) in stops)
        vehicles.append((t, f'  <vehicle id="bus{k}.{bus["line"]}" type="bus" depart="{t}" '
                         f'departLane="best" departSpeed="max" speedFactor="1.0">'
                         f'<route edges="{" ".join(edges)}"/>{calls}</vehicle>\n'))
    vehicles.sort(key=lambda v: v[0])
    with open(target, "w", encoding="utf-8") as f:
        f.write("<routes>\n" + VEHICLE_TYPES + "".join(v for _, v in vehicles) + "</routes>\n")


def write_stops(target):
    with open(target, "w", encoding="utf-8") as f:
        f.write("<additional>\n")
        for s in read("bus_stops.csv"):
            end = float(s["position_m"])
            f.write(f'  <busStop id="{s["stop_id"]}@{s["edge"]}" lane="{s["edge"]}_0" '
                    f'startPos="{end - 26:.1f}" endPos="{end:.1f}" name={quoteattr(s["name"])}/>\n')
        f.write("</additional>\n")
