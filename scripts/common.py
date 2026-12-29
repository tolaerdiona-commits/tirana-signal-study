"""Shared paths and corridor definitions."""
import os
from pathlib import Path

import sumo

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("SUMO_HOME", sumo.SUMO_HOME)
SUMO_HOME = Path(os.environ["SUMO_HOME"])
NET = ROOT / "network" / "corridor.net.xml"
INPUTS = ROOT / "data" / "inputs"


def binary(name):
    return str(SUMO_HOME / "bin" / name)


# Entry and exit roads: name -> OSM way id. Edge ids start with the way id.
ENTRIES = {
    "bajram_curri_west": "458516470",
    "zhan_dark_east": "514198843",
    "elbasan_south": "458516460",
    "bush_north": "229347201",
    "boulevard_south": "458516557",
    "boulevard_north": "1198776207",
    "papa_gjon_pali": "-4042272",
}
EXITS = {
    "bajram_curri_east": "245454178",
    "zhan_dark_west": "458516472",
    "elbasan_south": "256334740",
    "bush_north": "727918248",
    "boulevard_south": "37233867",
    "boulevard_north": "458516562",
    "papa_gjon_pali": "-554135069",
}


# Simulation clock: second 0 is 07:15. Vehicles due 07:30-08:30 are measured.
START_CLOCK = 7 * 3600 + 15 * 60
WARMUP = 900
MEASURE = 3600
DEMAND_END = 5400      # demand continues 15 min after the measured hour
SIM_END = 12600        # leaves up to 2 h for queues to clear


def find_edge(net, way):
    """First network edge whose id starts with an OSM way id."""
    hits = sorted(e.getID() for e in net.getEdges() if e.getID().split("#")[0] == way)
    if not hits:
        raise KeyError(f"way {way} is not in the network")
    return hits[0]


def car_lanes(edge):
    """Lanes cars can fully use. A bus lane shared with right turns does not count."""
    lanes = [lane for lane in edge.getLanes() if lane.allows("passenger")]
    return len([lane for lane in lanes if lane.allows("truck")]) or len(lanes)


# Demand levels, as shares of the volumes in car_demand_provisional.csv. The published
# volumes jam this model from about 0.7, so the levels bracket that point.
DEMAND_LEVELS = [0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.4]

# The RL agents trained on traffic levels drawn from this range. RL results outside it are labelled.
RL_TRAINING_LEVELS = (0.4, 1.0)


def outside_rl_training(strategy, scale):
    """1 for an RL result at a traffic level its agents never trained on."""
    low, high = RL_TRAINING_LEVELS
    return int(strategy.startswith("rl") and not low <= float(scale) <= high)
