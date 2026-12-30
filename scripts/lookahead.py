"""Version 2 of `sensors_ai`: better lessons, and a look ahead before hard choices.

Design: docs/sensors-plus-ai-v2-design.md. The lights are still run by teamwork.Overruled: sensors
decide, the AI may end a green early or hold it 6 s longer. Two things are new.

Lessons. As in version 1 a running simulation is copied, the copy makes the opposite choice, and
both are followed for 5 minutes. What is left after that is now valued with `queue_cost.json`:
how much one more vehicle on or outside each entry road costs until the end of the peak, measured from
hundreds of runs (scripts/queue_cost.py). Version 1 guessed this from how long a queue lasted, which
took a few waiting cars for a queue of more than an hour.

Look ahead (`Planner`). Where the networks see a possible gain, the AI plays both choices forward
in copies of the simulation. The copies do not know the future: the cars still to come are drawn
again at random from the usual volumes, and so are the speed preferences of the drivers and the
turns that vehicles make after the next junction.

Needs libsumo, and Linux or macOS (process fork).
"""
import json
import os
from unittest.mock import patch

import numpy as np
import sumolib
import traci

import make_demand
import simulate
from common import DEMAND_END, ENTRIES, NET, ROOT
from compare import plan_for
from rl import weights as entry_weights
from signals import STAGES
from teamwork import Brain, HOLD, team

FOLDER = ROOT / "results" / "sensors_ai_v2"
COSTS = FOLDER / "queue_cost.json"
AHEAD = 300             # seconds both choices are followed
TAIL = 90               # what is left is averaged over the last seconds, about one signal cycle
ROADS = len(ENTRIES)
_close = traci.close


def cost_table(scale):
    """[vehicles anywhere, extra if outside the model] x entry road, and when the peak is over."""
    if COSTS.exists():
        table = json.loads(COSTS.read_text())
        if str(scale) in table:
            return np.array(table[str(scale)]["cost"]), table[str(scale)]["over"]
    return np.zeros((2, ROADS)), 0


class Watcher:
    """Counts weighted vehicles every second, and can copy the simulation to try a choice."""

    def __init__(self, scale, seed):
        self.scale, self.seed = scale, seed
        self.rng = np.random.default_rng([seed, 7])
        self.net = sumolib.net.readNet(str(NET))
        ways = list(ENTRIES.values())
        by_way, _ = entry_weights(self.net, scale, False)
        self.weights = np.array([by_way[w] for w in ways])
        self.flows = make_demand.car_flows(self.net)
        self.car = [ways.index(edges[0].split("#")[0]) for edges, _ in self.flows]
        self.bus = [ways.index(b["from_way"]) for b in make_demand.read("buses.csv")]
        self.cost, self.over = cost_table(scale)
        self.inside, self.waiting = np.zeros(ROADS), np.zeros(ROADS)
        self.seconds, self.left = [], []        # weighted vehicles now; what may be left behind
        self.pipe, self.born = None, 0

    def entry(self, vehicle):
        kind, number = vehicle[:3], int(vehicle[3:].split(".")[0])
        return (self.bus if kind == "bus" else self.car)[number]

    def tick(self):
        for v in traci.simulation.getDepartedIDList():
            self.inside[self.entry(v)] += 1
        for v in traci.simulation.getArrivedIDList():
            self.inside[self.entry(v)] -= 1
        self.waiting = np.array([len(traci.edge.getPendingVehicles(e)) for e in self.edges])
        everyone = self.inside + self.waiting
        self.seconds.append(float(everyone @ self.weights))
        self.left.append(np.r_[everyone, self.waiting])
        if self.pipe and len(self.seconds) - self.born >= AHEAD:
            self.report()

    def outcome(self, at):
        """[weighted vehicle-seconds in the next `AHEAD` seconds, vehicles by entry road at the end
        of them, those of them waiting outside]. Seconds after the end of the run count as empty."""
        soon = sum(self.seconds[at:at + AHEAD])
        end = self.left[at + AHEAD - TAIL:at + AHEAD]
        return np.r_[soon, sum(end) / TAIL if end else np.zeros(2 * ROADS)]

    def worth(self, outcome, at):
        """One number, in weighted vehicle-seconds until the end of the peak."""
        remaining = max(0, self.over - at - AHEAD)
        return outcome[0] + (self.cost * outcome[1:].reshape(2, -1) @ self.weights).sum() * remaining

    def report(self):
        """Only in a copy: send what this choice cost, and stop."""
        os.write(self.pipe, self.outcome(self.born).tobytes())
        os._exit(0)

    def copy(self):
        """None in the copy. In the original: where the copy will report."""
        out, back = os.pipe()
        if os.fork():
            os.close(back)
            return out
        os.close(out)
        nothing = os.open(os.devnull, os.O_WRONLY)
        for fd in os.listdir("/proc/self/fd"):      # a copy must not write to the result files
            try:
                if os.readlink(f"/proc/self/fd/{fd}").endswith(".xml"):
                    os.dup2(nothing, int(fd))
            except OSError:
                pass
        self.pipe, self.born = back, len(self.seconds)
        return None

    @staticmethod
    def answer(out):
        with os.fdopen(out, "rb") as f:
            data = f.read()
        os.wait()
        if len(data) != 8 * (1 + 2 * ROADS):
            raise RuntimeError("a copy of the simulation failed")
        return np.frombuffer(data)

    def probe(self, junction, quiet, rule, done):
        return done

    def play(self, brain, guess_factor=1.0):
        """One whole run. Returns the usual measurements and the three junctions."""
        plan = {**plan_for("actuated", self.scale), "type": "rl",
                "agents": dict.fromkeys(STAGES, "")}
        view, junctions = team(plan, brain, self.scale)
        self.edges = list(view.entries.values())
        for j in junctions:
            j.probe = self.probe
        step = junctions[0].step

        def counted(quiet, asking=()):
            self.tick()
            return step(quiet, asking)

        def close(*a, **k):
            if self.pipe:
                self.report()
            return _close(*a, **k)

        junctions[0].step = counted
        by_name = {j.name: j for j in junctions}
        try:
            with patch.object(simulate.rl, "Agent", lambda name, *_, **__: by_name[name]), \
                    patch.object(simulate.dqn.Network, "load", lambda path: None), \
                    patch.object(traci, "close", close):
                # all vehicles are read before any copy is made: copies share the open file
                result = simulate.simulate(self.scale, self.seed, plan, guess_factor,
                                           extra=("--route-steps", "1000000"))
        finally:
            if self.pipe:       # a copy must never go on as if it were the original
                os._exit(1)
        return result, junctions


class Lessons(Watcher):
    """At random decision seconds, find out what the opposite choice would have cost."""

    ASK = {True: 0.4, False: 0.04}
    FROM = 300

    def __init__(self, scale, seed):
        super().__init__(scale, seed)
        self.found = []

    def probe(self, junction, quiet, rule, done):
        now = len(self.seconds)
        if self.pipe or now < self.FROM or now > DEMAND_END + 300 and not self.waiting.any() or (
                self.rng.random() > self.ASK[done]):
            return done
        seen = junction.inputs(quiet, rule, "ai")
        out = self.copy()
        if out is None:
            if done and not rule:       # the opposite of the AI's own "end now"
                junction.hold_until = junction.elapsed + HOLD
            return not done
        self.found.append((now, seen, rule, done, self.answer(out)))
        return done

    def learn(self, brain):
        """[(seen, sensor rule, vehicle-seconds saved by ending the green now, second, what ending
        now saved as in `outcome`)] and the score of the run"""
        result, _ = self.play(brain)
        rows = []
        for at, seen, rule, done, other in self.found:
            saved = (other - self.outcome(at)) * (1 if done else -1)
            rows.append((seen.astype(np.float32), rule, self.worth(saved, at), at, saved))
        return rows, simulate.score(result, 0)


class Planner(Watcher):
    """Plays both choices forward where the networks see a possible gain."""

    def __init__(self, scale, seed, group, start, futures=2, sure=0.0, every=2):
        super().__init__(scale, seed)
        self.group, self.begin, self.futures, self.sure = group, start, futures, sure
        self.every, self.asked, self.overruled = every, 0, 0
        self.shares = {}
        for edges, flow in self.flows:
            for i, e in enumerate(edges):
                self.shares.setdefault(e, []).append((edges[i:], flow))

    def imagine(self, seed):
        """Only in a copy: replace everything the city could not know."""
        rng, now = np.random.default_rng(seed), traci.simulation.getTime()
        here = set(traci.vehicle.getIDList())
        outside = {v for e in self.edges for v in traci.edge.getPendingVehicles(e)}
        for v in sorted(here | outside):
            if not v.startswith("car"):
                continue
            traci.vehicle.setSpeedFactor(v, float(np.clip(rng.normal(1, 0.1), 0.7, 1.3)))
            route, at = traci.vehicle.getRoute(v), traci.vehicle.getRoadID(v)
            if at.startswith(":"):
                continue
            rest = route[max(0, traci.vehicle.getRouteIndex(v)):]
            # the lane a driver chose shows the next turn; further ones are unknown
            known = 1 if v in outside else 3
            options = [(r, f) for r, f in self.shares.get(rest[0], [])
                       if list(r[:known]) == list(rest[:known])]
            if len(options) > 1:
                f = np.array([o[1] for o in options])
                traci.vehicle.setRoute(v, options[rng.choice(len(f), p=f / f.sum())][0])
        for v in self.coming(now):
            if v not in here and v not in outside:
                traci.vehicle.remove(v)
        until = min(now + AHEAD, DEMAND_END)
        if now < until:
            for i, (edges, flow) in enumerate(self.flows):
                n = rng.poisson(flow * self.scale * (until - now) / 3600)
                if n:
                    traci.route.add(f"new{i}", edges)
                for k in range(n):
                    name = f"car{i}.9{k:06d}"
                    traci.vehicle.add(name, f"new{i}", "car", f"{rng.uniform(now, until):.1f}",
                                      departLane="best", departSpeed="max")
                    traci.vehicle.setSpeedFactor(name,
                                                 float(np.clip(rng.normal(1, 0.1), 0.7, 1.3)))

    def coming(self, now):
        """Cars of the real demand that are due while the copy runs."""
        if not hasattr(self, "due"):
            rng = np.random.default_rng(self.seed)      # the same draws as make_demand.write
            self.due = []
            for i, (_, flow) in enumerate(self.flows):
                n = rng.poisson(flow * self.scale * DEMAND_END / 3600)
                rng.normal(1.0, 0.1, n)
                self.due += [(t, f"car{i}.{k}")
                             for k, t in enumerate(np.sort(rng.uniform(0, DEMAND_END, n)))]
            self.due.sort()
        times = [t for t, _ in self.due]
        lo, hi = np.searchsorted(times, [now - 2, now + AHEAD + 2])
        loaded = set(traci.vehicle.getLoadedIDList())
        return [v for _, v in self.due[lo:hi] if v in loaded]

    def probe(self, junction, quiet, rule, done):
        if self.pipe or not self.group or (not rule and junction.elapsed % self.every):
            return rule
        hint = junction.brain.gain(self.group - 1, junction.inputs(quiet, rule, "ai"))
        if (-hint if rule else hint) <= self.begin:
            return rule
        self.asked += 1
        saved = []
        for k in range(self.futures):
            seed = [self.seed, len(self.seconds), k]
            outs = []
            for choice in (rule, not rule):
                out = self.copy()
                if out is None:
                    self.imagine(seed)
                    return choice
                outs.append(out)
            keep, change = [self.worth(self.answer(o), len(self.seconds)) for o in outs]
            saved.append(keep - change)
        if np.mean(saved) > self.sure:
            self.overruled += 1
            return not rule
        return rule
