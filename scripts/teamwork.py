"""`sensors_ai`: sensors run the lights, and one AI adjusts the sensor settings live.

Design: docs/sensors-plus-ai-design.md.

Every junction runs the tuned sensor rule of actuated.py: end a green after a gap in traffic, or
at its maximum. When a green passes its minimum, and every 5 seconds after that, the AI looks at
all three junctions and may shift those two settings for this green. It cannot change stage order,
minimum greens, yellow, all-red or the pedestrian stage, and no maximum passes 90 s.

One small neural network serves all three junctions. Its last layer starts at zero, which changes
nothing, so an untrained AI is exactly the sensor-based control (tests/test_teamwork.py).

Two kinds of network:
  ai      sees the traffic at all three junctions
  static  control experiment: sees only which stage and traffic level it is, so it can learn one
          fixed shift for each. It shows how much of a gain is only extra tuning of the sensors.
"""
from unittest.mock import patch

import numpy as np
import sumolib
import traci
import traci.constants as tc

import dqn
import make_demand
import simulate
from actuated import Junction, detector_lanes
from common import DEMAND_LEVELS, ENTRIES, NET, find_edge
from compare import plan_for
from rl import MAX_GREEN, weights as entry_weights
from signals import STAGES, min_green, stage_greens

DECIDE_EVERY = 5
LIMIT = 1.5         # a setting changes at most by a factor exp(1.5), about 4.5
GAP_RANGE = 1, 10   # seconds
CAR = 7.5           # metres of lane per standing car
HIDDEN = 64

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
DECISIONS = list(SERVES)
CORRIDOR = len(STRETCH) + len(ENTRIES) + sum(len(s) + 1 for s in STAGES.values())
SIZE = {"ai": len(DECISIONS) + 7 + 5 + CORRIDOR, "static": len(DECISIONS) * len(DEMAND_LEVELS)}


def new_network(kind, seed):
    network = dqn.Network([SIZE[kind], HIDDEN, HIDDEN, 2] if kind == "ai" else [SIZE[kind], 2],
                          np.random.default_rng(seed))
    network.layers[-1][0][:] = 0
    return network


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
        self.time, self.junctions = None, []

    def start(self):
        for edges, _ in STRETCH.values():
            for edge in edges:
                traci.edge.subscribe(edge, [tc.LAST_STEP_VEHICLE_NUMBER])

    def update(self):
        now = traci.simulation.getTime()
        if now == self.time:
            return
        self.time = now
        waiting = {name: squash(len(traci.edge.getPendingVehicles(edge)))
                   for name, edge in self.entries.items()}
        seen = traci.edge.getAllSubscriptionResults()
        self.full = {name: min(1.0, sum(seen[e][tc.LAST_STEP_VEHICLE_NUMBER] for e in edges)
                               / self.room[name]) for name, (edges, _) in STRETCH.items()}
        self.outside = {name: waiting[entry] if entry else 0.0
                        for name, (_, entry) in STRETCH.items()}
        self.queues = list(waiting.values())

    def corridor(self):
        """Roads, outside queues and the stage of every junction."""
        self.update()
        values = [*self.full.values(), *self.queues]
        for j in self.junctions:
            values.extend(float(k == j.stage) for k in range(len(STAGES[j.name])))
            values.append((j.elapsed if j.part == 0 else 0) / 60)
        return values

    def around(self, name, stage):
        """The same roads as this green sees them."""
        self.update()
        empties, fills = SERVES[name, stage]
        rivals = {r for (j, k), (roads, _) in SERVES.items() if j == name and k != stage
                  for r in roads} - set(empties)
        mean = lambda table, roads: sum(table[r] for r in roads) / max(len(roads), 1)
        return [mean(self.full, empties), mean(self.outside, empties), mean(self.full, rivals),
                mean(self.outside, rivals), mean(self.full, fills),
                max(self.full[r] for r in fills), max(self.full[r] for r in empties)]


class Adjusted(Junction):
    """A sensor-run junction whose gap and maximum green the network may shift."""

    log = None

    def __init__(self, tls, plan, net, network, view, level, explore=0.0, rng=None):
        name = tls.getID()
        loops = [[loop for a in stage["watch"] for loop, _, _ in detector_lanes(net, a)]
                 for stage in STAGES[name]]
        super().__init__(tls, list(stage_greens(net, plan)[name]), loops, plan["max_gap"])
        self.tuned = list(self.maximum), self.max_gap
        self.network, self.view, self.level = network, view, level
        self.explore, self.rng, self.record = explore, rng, []
        self.static = network.layers[0][0].shape[0] == SIZE["static"]
        self.others = []
        self.shift = np.zeros(2)
        self.greens, self.changed, self.differs = 0, 0, False
        view.junctions.append(self)

    def start(self):
        if self.name == next(iter(STAGES)):
            self.view.start()

    def inputs(self, quiet):
        which = DECISIONS.index((self.name, self.stage))
        if self.static:
            values = np.zeros(SIZE["static"])
            values[which * len(DEMAND_LEVELS) + self.level] = 1
            return values
        gap = lambda loops: min(10.0, min((quiet[x] for x in loops), default=10.0)) / 10
        maximum, tuned_gap = self.tuned
        return np.array([
            *(float(k == which) for k in range(len(DECISIONS))),
            *self.view.around(self.name, self.stage),
            self.elapsed / 60, maximum[self.stage] / 60, tuned_gap / 10,
            gap(self.loops[self.stage]),
            gap([x for k, loops in enumerate(self.loops) if k != self.stage for x in loops]),
            *self.view.corridor()])

    def finished(self, quiet, asking):
        stage = STAGES[self.name][self.stage]
        if self.part or not stage["watch"] or self.elapsed < min_green(stage):
            return super().finished(quiet, asking)
        maximum, gap = self.tuned
        self.maximum[self.stage], self.max_gap = maximum[self.stage], gap
        alone = super().finished(quiet, asking)
        if (self.elapsed - min_green(stage)) % DECIDE_EVERY == 0:
            seen = self.inputs(quiet)
            self.shift = self.network(seen[None])[0]
            if self.explore:
                self.shift = self.shift + self.explore * self.rng.normal(size=2)
                self.record.append((traci.simulation.getTime(), seen, self.shift))
        longer, wider = np.exp(np.clip(self.shift, -LIMIT, LIMIT))
        self.maximum[self.stage] = float(np.clip(maximum[self.stage] * longer,
                                                 min_green(stage), MAX_GREEN))
        self.max_gap = float(np.clip(gap * wider, *GAP_RANGE))
        done = super().finished(quiet, asking)
        self.differs |= done != alone
        if done:
            self.greens += 1
            self.changed += self.differs
            self.differs = False
        return done


class Recorder:
    """For training: every 5 seconds the corridor's state, and the cost since then.

    The cost is the weighted number of vehicles that are in the model or waiting to enter it,
    second by second. Added up over a run, that is total travel time plus time held outside, so
    lowering it is the same as lowering the shared score.
    """

    EVERY = 5
    EXTRA = len(ENTRIES) + 1

    def __init__(self, scale, view, usual):
        """`usual` is a typical weighted number of vehicles at this level, to scale the cost."""
        net = sumolib.net.readNet(str(NET))
        by_way, _ = entry_weights(net, scale, False)
        self.car = [by_way[edges[0].split("#")[0]] for edges, _ in make_demand.car_flows(net)]
        self.bus = [by_way[b["from_way"]] for b in make_demand.read("buses.csv")]
        self.outside = {edge: by_way[ENTRIES[name]] for name, edge in view.entries.items()}
        self.view, self.usual, self.inside = view, usual, 0.0
        self.states, self.costs = [], []

    def weight(self, vehicle):
        kind, number = vehicle[:3], int(vehicle[3:].split(".")[0])
        return (self.bus if kind == "bus" else self.car)[number]

    def step(self):
        """Called once per simulated second."""
        self.inside += sum(map(self.weight, traci.simulation.getDepartedIDList()))
        self.inside -= sum(map(self.weight, traci.simulation.getArrivedIDList()))
        queues = {edge: len(traci.edge.getPendingVehicles(edge)) for edge in self.outside}
        now = (self.inside + sum(self.outside[e] * n for e, n in queues.items())) / self.usual
        if int(traci.simulation.getTime()) % self.EVERY == 0:
            self.states.append([*self.view.corridor(), *(n / 200 for n in queues.values()), now])
            self.costs.append(0.0)
        if self.costs:
            self.costs[-1] += now


def team(plan, network, scale, explore=0.0, seed=0):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    signals = {t.getID(): t for t in net.getTrafficLights()}
    view = View()
    return view, [Adjusted(signals[j], plan, net, network, view, DEMAND_LEVELS.index(scale),
                           explore, np.random.default_rng([seed, i])) for i, j in enumerate(STAGES)]


def run(scale, seed, network, guess_factor=1.0, **options):
    """One run: (measurements, share of greens that did not end at the second the sensors would
    have chosen)."""
    plan = {**plan_for("actuated", scale), "type": "rl", "agents": dict.fromkeys(STAGES, "")}
    _, made = team(plan, network, scale)
    by_name = {a.name: a for a in made}
    with patch.object(simulate.rl, "Agent", lambda name, *_, **__: by_name[name]), \
            patch.object(simulate.dqn.Network, "load", lambda path: None):
        result = simulate.simulate(scale, seed, plan, guess_factor, **options)
    return result, sum(a.changed for a in made) / sum(a.greens for a in made)
