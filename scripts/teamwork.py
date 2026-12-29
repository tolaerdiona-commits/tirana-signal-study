"""`sensors_ai`: sensors run the lights, and one AI adjusts the sensor settings live.

Design: docs/sensors-plus-ai-design.md.

Every junction runs the tuned sensor rule of actuated.py: end a green after a gap in traffic, or
at its maximum. Once per second the AI looks at all three junctions and may shift those two
settings, the gap and the maximum green. It cannot change stage order, minimum greens, yellow,
all-red or the pedestrian stage, and no maximum passes 90 s.

The AI is a policy with one weight per input. With all weights at zero it changes nothing, so an
untrained AI is exactly the sensor-based control (tests/test_teamwork.py).

`Static` is the control experiment: the same trainer and the same two settings, but one fixed
shift per traffic level and no view of the traffic. It shows how much of a gain is only extra
tuning of the sensors.
"""
from unittest.mock import patch

import numpy as np
import sumolib
import traci
import traci.constants as tc

import simulate
from actuated import Junction, detector_lanes
from common import DEMAND_LEVELS, ENTRIES, NET, find_edge
from compare import plan_for
from rl import MAX_GREEN
from signals import STAGES, min_green, stage_greens

LIMIT = 2.0         # a setting changes at most by a factor exp(2), about 7
GAP_RANGE = 1, 10   # seconds
CAR = 7.5           # metres of lane per standing car

# Stretches of road the AI looks at, and the entry whose outside queue belongs to each.
STRETCH = {
    "bajram_entry": (["458516470#1", "469955589#0"], "bajram_curri_west"),
    "east_1_to_2": (["514142310", "554135070#0"], None),
    "east_2_to_3": (["245454176", "256333136#0"], None),
    "east_exit": (["554135063"], None),
    "zhan_entry": (["514198843", "514198842"], "zhan_dark_east"),
    "west_3_to_1": (["295121379", "245454181#0"], None),
    "west_exit": (["458516472#1"], None),
    "elbasan": (["458516460", "256334739"], "elbasan_south"),
    "bush": (["229347201#0"], "bush_north"),
    "boulevard_s": (["458516557", "733048023#0"], "boulevard_south"),
    "boulevard_n": (["1198776207"], "boulevard_north"),
    "papa": (["-4042272"], "papa_gjon_pali"),
    "bridge_1": (["469773338", "469773340"], None),
    "bridge_3": (["295121388", "229347187"], None),
}
# For each stage: the stretches it empties and the stretches it fills.
SERVES = {
    ("J1_boulevard", 0): (["boulevard_s", "boulevard_n"], ["bridge_1", "east_1_to_2"]),
    ("J1_boulevard", 1): (["bridge_1"], ["east_1_to_2", "west_exit"]),
    ("J1_boulevard", 2): (["bajram_entry", "west_3_to_1"], ["east_1_to_2", "west_exit"]),
    ("J2_church", 0): (["east_1_to_2", "bajram_entry"], ["east_2_to_3"]),
    ("J2_church", 1): (["papa"], ["east_2_to_3"]),
    ("J3_elbasan", 0): (["bush"], ["bridge_3", "west_3_to_1"]),
    ("J3_elbasan", 1): (["elbasan"], ["bridge_3", "east_exit"]),
    ("J3_elbasan", 2): (["bridge_3"], ["west_3_to_1", "east_exit"]),
    ("J3_elbasan", 3): (["east_2_to_3", "zhan_entry"], ["east_exit", "west_3_to_1"]),
}
RING_STAGE = {"J1_boulevard": 2, "J2_church": 0, "J3_elbasan": 3}
INPUTS = ["always 1", "vehicles on the roads this green empties", "queue outside those roads",
          "vehicles on this junction's other roads", "queue outside those other roads",
          "vehicles on the roads this green fills", "queue outside the whole model",
          "vehicles in the whole model", "next junction gives green to the ring road",
          "third junction gives green to the ring road"]
SHAPE = {"ai": (len(SERVES), len(INPUTS), 2), "static": (len(SERVES), len(DEMAND_LEVELS), 2)}


def squash(vehicles):
    """0 for no queue, about 0.5 for 10 vehicles, 1 for 100."""
    return np.log10(1 + vehicles) / 2


class View:
    """The state of the whole corridor, read at most once per simulated second."""

    def __init__(self):
        net = sumolib.net.readNet(str(NET))
        self.room = {name: sum(net.getEdge(e).getLength() * net.getEdge(e).getLaneNumber()
                               for e in edges) / CAR for name, (edges, _) in STRETCH.items()}
        self.entries = {name: find_edge(net, way) for name, way in ENTRIES.items()}
        self.time = None

    def start(self):
        for edges, _ in STRETCH.values():
            for edge in edges:
                traci.edge.subscribe(edge, [tc.LAST_STEP_VEHICLE_NUMBER])

    def update(self):
        now = traci.simulation.getTime()
        if now == self.time:
            return
        self.time = now
        waiting = {name: len(traci.edge.getPendingVehicles(edge))
                   for name, edge in self.entries.items()}
        seen = traci.edge.getAllSubscriptionResults()
        count = {name: sum(seen[e][tc.LAST_STEP_VEHICLE_NUMBER] for e in edges)
                 for name, (edges, _) in STRETCH.items()}
        self.full = {name: min(1.0, n / self.room[name]) for name, n in count.items()}
        self.outside = {name: squash(waiting[entry]) if entry else 0.0
                        for name, (_, entry) in STRETCH.items()}
        self.all_outside = squash(sum(waiting.values())) / 1.5
        self.all_inside = sum(count.values()) / sum(self.room.values())

    def inputs(self, name, stage, others):
        self.update()
        empties, fills = SERVES[name, stage]
        rivals = {r for (j, k), (roads, _) in SERVES.items() if j == name and k != stage
                  for r in roads} - set(empties)
        top = lambda table, roads: max((table[r] for r in roads), default=0.0)
        return np.array([1.0, top(self.full, empties), top(self.outside, empties),
                         top(self.full, rivals), top(self.outside, rivals), top(self.full, fills),
                         self.all_outside, self.all_inside,
                         *(float(o.stage == RING_STAGE[o.name] and o.part == 0) for o in others)])


class Locked(Exception):
    """No vehicle has reached its destination for a long time."""


class Adjusted(Junction):
    """A sensor-run junction whose gap and maximum green the policy may shift."""

    log = None

    def __init__(self, tls, plan, net, weights, view=None, level=None,
                 patience=None):
        name = tls.getID()
        loops = [[loop for a in stage["watch"] for loop, _, _ in detector_lanes(net, a)]
                 for stage in STAGES[name]]
        super().__init__(tls, list(stage_greens(net, plan)[name]), loops, plan["max_gap"])
        self.tuned = list(self.maximum), self.max_gap
        self.view, self.level = view, level
        self.weights = {k: weights[i] for i, (j, k) in enumerate(SERVES) if j == name}
        self.others = []
        self.patience, self.idle = patience, 0
        self.greens, self.changed = 0, 0  # finished greens, and those the sensors would not match

    def start(self):
        if self.view and self.name == next(iter(STAGES)):
            self.view.start()

    def step(self, quiet, asking=()):
        if self.patience:
            self.idle = 0 if traci.simulation.getArrivedNumber() else self.idle + 1
            if self.idle > self.patience:
                raise Locked
        return super().step(quiet, asking)

    def finished(self, quiet, asking):
        stage = STAGES[self.name][self.stage]
        if self.part or not stage["watch"] or self.elapsed < min_green(stage):
            return super().finished(quiet, asking)
        maximum, gap = self.tuned
        self.maximum[self.stage], self.max_gap = maximum[self.stage], gap
        alone = super().finished(quiet, asking)
        weights = self.weights[self.stage]
        if self.view:
            others = [o for o in self.others if o.name != self.name]
            shift = self.view.inputs(self.name, self.stage, others) @ weights
        else:
            shift = weights[self.level]
        longer, wider = np.exp(np.clip(shift, -LIMIT, LIMIT))
        self.maximum[self.stage] = float(np.clip(maximum[self.stage] * longer,
                                                 min_green(stage), MAX_GREEN))
        self.max_gap = float(np.clip(gap * wider, *GAP_RANGE))
        done = super().finished(quiet, asking)
        self.differs = getattr(self, "differs", False) or done != alone
        if done:
            self.greens += 1
            self.changed += self.differs
            self.differs = False
        return done


def run(scale, seed, weights, kind="ai", guess_factor=1.0, patience=None, **options):
    """One run: (measurements, share of greens that ended at another second than the sensors
    would have ended them). With `patience`, raises Locked after that many seconds in which no
    vehicle arrives; training uses it to skip the rest of a jammed run."""
    plan = {**plan_for("actuated", scale), "type": "rl", "agents": dict.fromkeys(STAGES)}
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    signals = {t.getID(): t for t in net.getTrafficLights()}
    weights = np.reshape(weights, SHAPE[kind])
    view = View() if kind == "ai" else None
    made = []

    def make(name, *_, **__):
        made.append(Adjusted(signals[name], plan, net, weights, view, DEMAND_LEVELS.index(scale),
                             patience))
        return made[-1]

    with patch.object(simulate.rl, "Agent", make), \
            patch.object(simulate.dqn.Network, "load", lambda path: None), \
            patch.dict(plan, {"agents": dict.fromkeys(STAGES, "")}):
        result = simulate.simulate(scale, seed, plan, guess_factor, **options)
    return result, sum(a.changed for a in made) / sum(a.greens for a in made)
