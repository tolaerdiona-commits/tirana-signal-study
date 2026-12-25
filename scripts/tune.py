"""Tune the fixed-time and actuated plans separately for each demand level.

Tuning uses its own random seeds, never the ones used for the comparison. The objective is
`simulate.score`, the same one the RL agent is trained and chosen for.

Fixed-time: try cycle lengths, then improve offsets and green shares one at a time.
Actuated: try every combination of maximum cycle and gap time, then improve the maximum green
of each stage and the gap one at a time, twice over. No maximum exceeds the RL agent's 90 s.
Actuated with bus priority: the actuated plan, trying every combination of the priority rules
at one junction after another, twice over. Having no priority at a junction is one option.

The search uses two seeds. Its five best plans are then run on four seeds to pick the winner.
The bus priority search is short and uses the four seeds throughout.

Usage: python scripts/tune.py [--scales 0.6 1.0] [--bus-only]
With --bus-only the other plans are kept and only the bus priority rules are tuned again.
"""
import argparse
import copy
import csv
import json
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import sumolib

from common import DEMAND_LEVELS, NET, ROOT
from rl import MAX_GREEN
from signals import PEDESTRIAN, STAGES, greens, min_green, stage_greens
from simulate import score, simulate

SEARCH_SEEDS = [101, 102]
FINAL_SEEDS = [101, 102, 103, 104]
FINALISTS = 5
CYCLES = [70, 80, 90, 100, 120, 140, 160]
MAX_CYCLES = [80, 100, 120, 150]
GAPS = [2, 3, 4]


def evaluate(job):
    scale, seed, plan = job
    return score(simulate(scale, seed, plan), bool(plan.get("bus")))


class Search:
    def __init__(self, pool, scale, log):
        self.pool, self.scale, self.log = pool, scale, log
        self.tried = {}  # plan as text -> mean score on the search seeds

    def best(self, plans, seeds=SEARCH_SEEDS):
        jobs = [(self.scale, s, p) for p in plans for s in seeds]
        values = list(self.pool.map(evaluate, jobs))
        n = len(seeds)
        means = [sum(values[i * n:(i + 1) * n]) / n for i in range(len(plans))]
        for mean, plan in zip(means, plans):
            text = json.dumps(plan)
            self.log.append({"scale": self.scale, "seeds": n, "score_s": round(mean, 1),
                             "plan": text})
            self.tried[text] = mean
        i = min(range(len(plans)), key=means.__getitem__)
        return means[i], plans[i]

    def final(self):
        leaders = sorted(self.tried, key=self.tried.get)[:FINALISTS]
        return self.best([json.loads(p) for p in leaders], FINAL_SEEDS)


def valid(plan):
    try:
        for j, stages in STAGES.items():
            greens(stages, {}, plan["cycle"])
    except ValueError:
        return False
    return True


def tune_fixed(search):
    base = {"type": "fixed", "weights": {j: [1.0] * len(s) for j, s in STAGES.items()},
            "offsets": {j: 0 for j in STAGES}}
    value, plan = search.best([{**base, "cycle": c} for c in CYCLES])
    moves = []
    for j in ("J2_church", "J3_elbasan"):  # J1 is the reference
        moves.append([("offsets", j, k) for k in (0.17, 0.33, 0.5, 0.67, 0.83)])
    for j, stages in STAGES.items():
        moves.append([("weights", j, i, f) for i, s in enumerate(stages) if s["watch"] for f in (0.8, 1.25)])
    moves.append([("cycle", d) for d in (-10, 10)])
    for group in moves:
        options = []
        for move in group:
            new = copy.deepcopy(plan)
            if move[0] == "offsets":
                new["offsets"][move[1]] = round(move[2] * plan["cycle"])
            elif move[0] == "weights":
                new["weights"][move[1]][move[2]] *= move[3]
            else:
                new["cycle"] += move[1]
            if valid(new):
                options.append(new)
        found, candidate = search.best(options)
        if found < value:
            value, plan = found, candidate
    return search.final()


def tune_actuated(search):
    value, plan = search.best([{"type": "actuated", "max_cycle": c, "max_gap": g}
                               for c in MAX_CYCLES for g in GAPS])
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    maximum = {j: [min(MAX_GREEN, g) if s["watch"] else PEDESTRIAN
                   for g, s in zip(green, STAGES[j])]
               for j, green in stage_greens(net, plan).items()}
    plan = {"type": "actuated", "max_greens": maximum, "max_gap": plan["max_gap"]}
    for _ in range(2):
        for j, stages in STAGES.items():
            for i, stage in enumerate(stages):
                if not stage["watch"]:
                    continue
                now = plan["max_greens"][j][i]
                options = []
                for new in {max(min_green(stage), round(now * 0.7)),
                            min(MAX_GREEN, max(now + 4, round(now * 1.4)))} - {now}:
                    options.append(copy.deepcopy(plan))
                    options[-1]["max_greens"][j][i] = new
                found, candidate = search.best(options)
                if found < value:
                    value, plan = found, candidate
        found, candidate = search.best([{**plan, "max_gap": plan["max_gap"] + d}
                                        for d in (-1, 1)])
        if found < value:
            value, plan = found, candidate
    return search.final()


def tune_bus(search, plan):
    rules = [{"extend": x, "early": e} for x in (0, 10, 20) for e in (False, True)]
    value, plan = search.best([{**plan, "bus": {j: rules[0] for j in STAGES}}], FINAL_SEEDS)
    for _ in range(2):
        for j in STAGES:
            options = [{**plan, "bus": {**plan["bus"], j: r}} for r in rules]
            options = [o for o in options if json.dumps(o) not in search.tried]
            if not options:
                continue
            found, candidate = search.best(options, FINAL_SEEDS)
            if found < value:
                value, plan = found, candidate
    return value, plan


def tune(pool, scale, bus_only=False):
    folder = ROOT / "results" / "tuning"
    if bus_only:
        plans = json.loads((folder / f"plans_{scale}.json").read_text())
        with open(folder / f"trials_{scale}.csv") as f:
            log = [r for r in csv.DictReader(f) if '"bus"' not in r["plan"]]
    else:
        log, plans = [], {}
        tune_without_bus(pool, scale, log, plans)
    value, plans["actuated_bus"] = tune_bus(Search(pool, scale, log), plans["actuated"])
    print(scale, "actuated_bus", round(value, 1), plans["actuated_bus"]["bus"], flush=True)
    (folder / f"plans_{scale}.json").write_text(json.dumps(plans, indent=1) + "\n")
    with open(folder / f"trials_{scale}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(log[0]))
        w.writeheader()
        w.writerows(log)


def tune_without_bus(pool, scale, log, plans):
    value, plans["fixed_tuned"] = tune_fixed(Search(pool, scale, log))
    print(scale, "fixed_tuned", round(value, 1), plans["fixed_tuned"], flush=True)
    value, plans["actuated"] = tune_actuated(Search(pool, scale, log))
    print(scale, "actuated", round(value, 1), plans["actuated"], flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scales", type=float, nargs="+", default=DEMAND_LEVELS)
    p.add_argument("--bus-only", action="store_true")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    (ROOT / "results" / "tuning").mkdir(exist_ok=True)
    with ProcessPoolExecutor(a.workers) as pool, ThreadPoolExecutor(len(a.scales)) as threads:
        list(threads.map(lambda scale: tune(pool, scale, a.bus_only), a.scales))


if __name__ == "__main__":
    main()
