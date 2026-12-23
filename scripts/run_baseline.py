"""Run the fixed-time baseline and summarise it.

Usage: python scripts/run_baseline.py [--scales 0.6 1.0] [--seeds 1 2 3]
"""
import argparse
import csv
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import make_demand
import signals
from common import MEASURE, NET, ROOT, SIM_END, WARMUP, binary

FIELDS = ["scale", "seed", "cars", "car_delay_s", "car_travel_time_s", "buses", "bus_delay_s",
          "mean_queued_veh", "max_waiting_to_enter", "unfinished", "teleports", "collisions"]


def simulate(scale, seed):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        make_demand.write(d / "vehicles.rou.xml", scale, seed)
        make_demand.write_stops(d / "stops.add.xml")
        signals.write(d / "signals.add.xml")
        subprocess.run([
            binary("sumo"), "-n", str(NET), "-r", str(d / "vehicles.rou.xml"),
            "-a", ",".join(str(d / f"{n}.add.xml") for n in ("stops", "signals")),
            "--seed", str(seed), "--end", str(SIM_END), "--step-length", "1",
            "--time-to-teleport", "-1", "--collision.action", "warn",
            "--tripinfo-output", str(d / "trips.xml"),
            "--tripinfo-output.write-unfinished", "--tripinfo-output.write-undeparted",
            "--summary-output", str(d / "summary.xml"),
            "--no-step-log", "--no-warnings", "--duration-log.disable",
        ], check=True)
        return {"scale": scale, "seed": seed, **summarise(d)}


def delay(trip):
    """Seconds lost to traffic and signals, plus time held outside the network."""
    return float(trip.get("timeLoss")) + float(trip.get("departDelay"))


def summarise(folder):
    trips = ET.parse(folder / "trips.xml").getroot().findall("tripinfo")
    measured = {"car": [], "bus": []}
    unfinished = 0
    for t in trips:
        depart = float(t.get("depart"))
        due = (depart if depart >= 0 else SIM_END) - float(t.get("departDelay"))
        if WARMUP <= due < WARMUP + MEASURE:
            measured["bus" if t.get("vType") == "bus" else "car"].append(t)
            unfinished += float(t.get("arrival")) < 0
    steps = ET.parse(folder / "summary.xml").getroot().findall("step")
    window = [s for s in steps if WARMUP <= float(s.get("time")) < WARMUP + MEASURE]
    mean = lambda xs: round(sum(xs) / len(xs), 1)
    return {
        "cars": len(measured["car"]),
        "car_delay_s": mean([delay(t) for t in measured["car"]]),
        "car_travel_time_s": mean([float(t.get("duration")) + float(t.get("departDelay"))
                                   for t in measured["car"]]),
        "buses": len(measured["bus"]),
        "bus_delay_s": mean([delay(t) for t in measured["bus"]]),
        # halted in the network plus held outside it
        "mean_queued_veh": mean([int(s.get("halting")) + int(s.get("waiting")) for s in window]),
        "max_waiting_to_enter": max(int(s.get("waiting")) for s in steps),
        "unfinished": unfinished,
        "teleports": int(steps[-1].get("teleports")),
        "collisions": int(steps[-1].get("collisions")),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scales", type=float, nargs="+", default=[0.6, 0.8, 1.0, 1.2, 1.4])
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--out", default=str(ROOT / "results" / "baseline_provisional.csv"))
    a = p.parse_args()
    cases = [(s, k) for s in a.scales for k in a.seeds]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda c: simulate(*c), cases))
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
