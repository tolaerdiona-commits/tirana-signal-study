"""Run one simulation and summarise it. compare.py and tune.py build on this."""
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import actuated
import dqn
import make_demand
import rl
import signals
from common import MEASURE, NET, ROOT, SIM_END, WARMUP, binary

def simulate(scale, seed, plan=None, guess_factor=1.0, extra=(), extra_files=()):
    """One run. Same scale and seed means the same vehicles, whatever the plan.

    `extra` is a list of further SUMO options, `extra_files` further SUMO additional files.
    """
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        make_demand.write(d / "vehicles.rou.xml", scale, seed, guess_factor)
        make_demand.write_stops(d / "stops.add.xml")
        signals.write(d / "signals.add.xml", plan)
        files = ["stops", "signals"]
        sensor_based = plan is not None and plan["type"] in ("actuated", "rl")
        if sensor_based:
            actuated.write_detectors(d / "detectors.add.xml")
            files.append("detectors")
        command = [
            binary("sumo"), "-n", str(NET), "-r", str(d / "vehicles.rou.xml"),
            "-a", ",".join([*(str(d / f"{n}.add.xml") for n in files), *map(str, extra_files)]),
            "--seed", str(seed), "--end", str(SIM_END), "--step-length", "1",
            "--time-to-teleport", "-1", "--collision.action", "warn",
            "--tripinfo-output", str(d / "trips.xml"),
            "--tripinfo-output.write-unfinished", "--tripinfo-output.write-undeparted",
            "--summary-output", str(d / "summary.xml"),
            "--no-step-log", "--no-warnings", "--duration-log.disable", *extra,
        ]
        if sensor_based:
            agents = []
            if plan["type"] == "rl":
                agents = [rl.Agent(j, dqn.Network.load(ROOT / path))
                          for j, path in plan["agents"].items()]
            actuated.run(command, plan, agents)
        else:
            subprocess.run(command, check=True)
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
        "all_delay_s": mean([delay(t) for kind in measured.values() for t in kind]),
        "teleports": int(steps[-1].get("teleports")),
        "collisions": int(steps[-1].get("collisions")),
    }
