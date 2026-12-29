"""`sensors_ai`: sensors run the lights, and one AI may overrule them.

Design: docs/sensors-plus-ai-design.md.

Every junction runs the tuned sensor rule of actuated.py: end a green after a gap in traffic, or
at its maximum. Each second after a green's minimum the AI looks at all three junctions and
predicts what ending the green now would gain or lose for the whole corridor. It overrules the
sensors only when the prediction against them is larger than a margin: it ends a green early, or
holds it for another 6 seconds, up to 90 s. Stage order, minimum greens, yellow, all-red and the
pedestrian stage are out of its reach.

One small set of neural networks (their average counts) serves all three junctions. Without
networks nothing is overruled, so that is exactly the sensor-based control
(tests/test_teamwork.py).

Two kinds of AI:
  ai      sees the traffic at all three junctions
  static  control experiment: sees only stage, traffic level, seconds of green and the sensor
          rule, so it can only learn better fixed settings. It shows how much of a gain is just
          extra tuning of the sensors.
"""
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import sumolib
import traci
import traci.constants as tc

import actuated
import dqn
import make_demand
import signals
import simulate
from actuated import Junction, detector_lanes
from common import DEMAND_LEVELS, ENTRIES, NET, binary, find_edge
from compare import plan_for
from rl import MAX_GREEN, weights as entry_weights
from signals import STAGES, min_green, stage_greens

HOLD = 6            # seconds a green is held when the AI overrules "move on"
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
DECISIONS = list(SERVES)
CORRIDOR = len(STRETCH) + len(ENTRIES) + sum(len(s) + 1 for s in STAGES.values())
SIZE = {"ai": len(DECISIONS) + 7 + 6 + CORRIDOR,
        "static": len(DECISIONS) * len(DEMAND_LEVELS) * 3}


class Brain:
    """Groups of networks that vote. Positive output: ending the green now is better.

    The answer is a group's average, moved towards zero by how much its networks disagree.
    `plan` has one entry per traffic level, as the sensors have a tuned plan for each: which group
    to ask, and the margin, how sure it must be before it overrules the sensors. None leaves the
    level to the sensors.
    """

    def __init__(self, kind="ai", groups=(), plan=None):
        self.kind, self.groups = kind, [list(g) for g in groups]
        self.plan = plan or [None] * len(DEMAND_LEVELS)

    def gain(self, group, seen):
        votes = np.array([n(seen[None])[0, 0] for n in self.groups[group]])
        mean = votes.mean()
        return float(np.sign(mean) * max(0.0, abs(mean) - votes.std()))

    def save(self, path):
        used = sorted({x[0] for x in self.plan if x})
        plan = [[used.index(x[0]), x[1]] if x else None for x in self.plan]
        np.savez_compressed(path, about=json.dumps({"kind": self.kind, "plan": plan}),
                            **{f"g{g}_n{i}_{n}{k}": v.astype(np.float32)
                               for g, group in enumerate(used)
                               for i, net in enumerate(self.groups[group])
                               for k, layer in enumerate(net.layers) for n, v in zip("wb", layer)})

    @classmethod
    def load(cls, path):
        with np.load(path) as f:
            about, groups = json.loads(str(f["about"])), []
            while f"g{len(groups)}_n0_w0" in f.files:
                group = []
                while (start := f"g{len(groups)}_n{len(group)}_") + "w0" in f.files:
                    net = object.__new__(dqn.Network)
                    depth = sum(x.startswith(start + "w") for x in f.files)
                    net.layers = [[f[f"{start}w{k}"].astype(float), f[f"{start}b{k}"].astype(float)]
                                  for k in range(depth)]
                    group.append(net)
                groups.append(group)
        return cls(about["kind"], groups, about["plan"])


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


class Overruled(Junction):
    """A sensor-run junction that the AI may overrule."""

    log = None

    def __init__(self, tls, plan, net, brain, view, level):
        name = tls.getID()
        loops = [[loop for a in stage["watch"] for loop, _, _ in detector_lanes(net, a)]
                 for stage in STAGES[name]]
        super().__init__(tls, list(stage_greens(net, plan)[name]), loops, plan["max_gap"])
        self.brain, self.view, self.level = brain, view, level
        self.others = []
        self.hold_until = 0         # seconds of green
        self.probe = None           # set by Laboratory
        self.greens, self.early, self.held = 0, 0, 0
        view.junctions.append(self)

    def start(self):
        if self.name == next(iter(STAGES)):
            self.view.start()

    def inputs(self, quiet, rule, kind):
        which = DECISIONS.index((self.name, self.stage))
        if kind == "static":
            values = np.zeros((3, len(DECISIONS), len(DEMAND_LEVELS)))
            values[:, which, self.level] = 1, self.elapsed / 60, float(rule)
            return values.ravel()
        gap = lambda loops: min(10.0, min((quiet[x] for x in loops), default=10.0)) / 10
        return np.array([
            *(float(k == which) for k in range(len(DECISIONS))),
            *self.view.around(self.name, self.stage), float(rule),
            self.elapsed / 60, self.maximum[self.stage] / 60, self.max_gap / 10,
            gap(self.loops[self.stage]),
            gap([x for k, loops in enumerate(self.loops) if k != self.stage for x in loops]),
            *self.view.corridor()])

    def finished(self, quiet, asking):
        rule = super().finished(quiet, asking)
        stage = STAGES[self.name][self.stage]
        if self.part or not stage["watch"] or self.elapsed < min_green(stage):
            return rule
        if self.elapsed >= max(MAX_GREEN, self.maximum[self.stage]):
            done = True
        elif self.elapsed < self.hold_until:
            return False
        else:
            done = rule
            if self.brain.plan[self.level]:
                group, margin = self.brain.plan[self.level]
                gain = self.brain.gain(group, self.inputs(quiet, rule, self.brain.kind))
                if rule and gain < -margin:
                    done = False
                elif not rule and gain > margin:
                    done = True
            if self.probe:
                done = self.probe(self, quiet, rule, done)
        if done:
            self.greens += 1
            self.early += not rule
            self.held += self.hold_until > 0
            self.hold_until = 0
        elif rule:
            self.hold_until = self.elapsed + HOLD
        return done


def team(plan, brain, scale):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    lights = {t.getID(): t for t in net.getTrafficLights()}
    view = View()
    level = min(range(len(DEMAND_LEVELS)), key=lambda i: abs(DEMAND_LEVELS[i] - scale))
    return view, [Overruled(lights[j], plan, net, brain, view, level) for j in STAGES]


def run(scale, seed, brain, guess_factor=1.0, **options):
    """One run: (measurements, share of greens ended early, share of greens held longer)."""
    plan = {**plan_for("actuated", scale), "type": "rl", "agents": dict.fromkeys(STAGES, "")}
    _, made = team(plan, brain, scale)
    by_name = {a.name: a for a in made}
    with patch.object(simulate.rl, "Agent", lambda name, *_, **__: by_name[name]), \
            patch.object(simulate.dqn.Network, "load", lambda path: None):
        result = simulate.simulate(scale, seed, plan, guess_factor, **options)
    greens = sum(a.greens for a in made)
    return result, sum(a.early for a in made) / greens, sum(a.held for a in made) / greens


class Laboratory:
    """Finds out what single decisions are worth, by trying both choices in the same traffic.

    At random decision seconds the running simulation is copied (a process fork). The copy makes
    the opposite choice, then both go on under the same rules for `AHEAD` seconds. What a choice
    costs is the difference in weighted vehicles in the corridor or queued outside it:
      soon   added up over those seconds
      late   what is left at the end of them, for every entry road, times how much longer that
             road's outside queue lasted in the original run. A vehicle lost from a lasting queue
             delays everyone behind it until the queue is gone; without a queue this part is zero.
    The weights are those of the shared score.

    Needs libsumo, which runs SUMO inside this process, and Linux or macOS.
    """

    AHEAD = 300
    START = 600
    PAUSE = 120
    ASK = {True: 0.25, False: 0.025}    # chance to test a second where the green would end / go on

    def __init__(self, scale, seed, brain, end):
        self.scale, self.seed, self.brain, self.end = scale, seed, brain, end
        self.rng = np.random.default_rng(seed)
        self.count, self.queued, self.found = [], [], []
        self.pipe, self.born = None, None

    def entry(self, vehicle):
        kind, number = vehicle[:3], int(vehicle[3:].split(".")[0])
        return (self.bus if kind == "bus" else self.car)[number]

    def tick(self):
        """Once per simulated second: weighted vehicles by entry. A copy reports and stops."""
        for vehicle in traci.simulation.getDepartedIDList():
            self.inside[self.entry(vehicle)] += 1
        for vehicle in traci.simulation.getArrivedIDList():
            self.inside[self.entry(vehicle)] -= 1
        waiting = np.array([len(traci.edge.getPendingVehicles(e)) for e in self.edges])
        self.queued.append(waiting > 0)
        self.count.append((self.inside + waiting) * self.weights)
        if self.pipe and len(self.count) - self.born >= self.AHEAD:
            os.write(self.pipe, np.array(self.count[self.born:], np.float32).tobytes())
            os._exit(0)

    def probe(self, junction, quiet, rule, done):
        now = int(traci.simulation.getTime())
        if self.pipe or not self.START <= now <= self.end - self.AHEAD - 5 or (
                self.rng.random() > self.ASK[done]):
            return done
        seen = [junction.inputs(quiet, rule, kind) for kind in SIZE]
        out, back = os.pipe()
        if os.fork() == 0:
            os.close(out)
            self.pipe, self.born = back, len(self.count)
            if done and not rule:       # the opposite of the AI's own "end now"
                junction.hold_until = junction.elapsed + HOLD
            return not done
        os.close(back)
        with os.fdopen(out, "rb") as f:
            data = f.read()
        os.wait()
        if len(data) == 4 * self.AHEAD * len(ENTRIES):
            other = np.frombuffer(data, np.float32).reshape(self.AHEAD, -1)
            self.found.append((len(self.count), rule, done, seen, other))
        return done

    def work(self):
        """Tested decisions: (inputs per kind, sensor rule, choice, what ending now saved soon,
        and late)."""
        plan = plan_for("actuated", self.scale)
        net = sumolib.net.readNet(str(NET))
        by_way, _ = entry_weights(net, self.scale, False)
        ways = list(ENTRIES.values())
        self.weights = np.array([by_way[way] for way in ways])
        self.car = [ways.index(edges[0].split("#")[0]) for edges, _ in make_demand.car_flows(net)]
        self.bus = [ways.index(b["from_way"]) for b in make_demand.read("buses.csv")]
        self.inside = np.zeros(len(ways))
        view, junctions = team(plan, self.brain, self.scale)
        self.edges = list(view.entries.values())
        for j in junctions:
            j.probe = self.probe
        first, step = junctions[0], junctions[0].step

        def counted(quiet, asking=()):
            self.tick()
            return step(quiet, asking)

        first.step = counted
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            make_demand.write(d / "vehicles.rou.xml", self.scale, self.seed)
            make_demand.write_stops(d / "stops.add.xml")
            signals.write(d / "signals.add.xml")
            actuated.write_detectors(d / "detectors.add.xml")
            files = ",".join(str(d / f"{n}.add.xml") for n in ("stops", "signals", "detectors"))
            command = [binary("sumo"), "-n", str(NET), "-r", str(d / "vehicles.rou.xml"),
                       "-a", files, "--seed", str(self.seed), "--step-length", "1",
                       "--route-steps", "1000000",  # read all vehicles before any copy is made
                       "--time-to-teleport", "-1", "--no-step-log", "--no-warnings",
                       "--duration-log.disable"]
            try:
                actuated.run(command, plan, junctions, self.end)
            finally:
                if self.pipe:           # a copy must never go on as if it were the original
                    os._exit(1)
        count, rows = np.array(self.count, np.float32), []
        lasts, queued = np.zeros((len(count) + 1, count.shape[1])), np.array(self.queued)
        for t in range(len(count) - 1, -1, -1):
            # a queue is over once the entry has been free for `PAUSE` seconds
            still = queued[t:t + self.PAUSE].any(0)
            lasts[t] = np.where(still, lasts[t + 1] + 1, 0)
        for at, rule, done, seen, other in self.found:
            mine = count[at:at + self.AHEAD]
            if len(mine) == self.AHEAD:
                saved = (other - mine) if done else (mine - other)
                late = saved[-60:].mean(0) * lasts[at + self.AHEAD - 1]
                rows.append((seen, rule, done, float(saved.sum()), float(late.sum())))
        return rows
