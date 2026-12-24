"""Tune the fixed-time and actuated plans separately for each demand level.

Tuning uses its own random seeds, never the ones used for the comparison. The objective is
average delay over all vehicles.

Fixed-time: try cycle lengths, then improve offsets and green shares one at a time.
Actuated: try every combination of maximum cycle and gap time.

Usage: python scripts/tune.py [--scales 0.6 1.0]
"""
import argparse
import copy
import csv
import json
from concurrent.futures import ProcessPoolExecutor

from common import DEMAND_LEVELS, ROOT
from signals import STAGES, greens
from simulate import simulate

TUNING_SEEDS = [101, 102]
CYCLES = [70, 80, 90, 100, 120, 140, 160]
MAX_CYCLES = [80, 100, 120, 150]
GAPS = [2, 3, 4]


def score(job):
    scale, seed, plan = job
    return simulate(scale, seed, plan)["all_delay_s"]


class Search:
    def __init__(self, pool, scale, log):
        self.pool, self.scale, self.log = pool, scale, log

    def best(self, plans):
        jobs = [(self.scale, s, p) for p in plans for s in TUNING_SEEDS]
        values = list(self.pool.map(score, jobs))
        n = len(TUNING_SEEDS)
        means = [sum(values[i * n:(i + 1) * n]) / n for i in range(len(plans))]
        self.log.extend({"scale": self.scale, "delay_s": round(m, 1), "plan": json.dumps(p)}
                        for m, p in zip(means, plans))
        i = min(range(len(plans)), key=means.__getitem__)
        return means[i], plans[i]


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
    return value, plan


def tune_actuated(search):
    return search.best([{"type": "actuated", "max_cycle": c, "max_gap": g}
                        for c in MAX_CYCLES for g in GAPS])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scales", type=float, nargs="+", default=DEMAND_LEVELS)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    folder = ROOT / "results" / "tuning"
    folder.mkdir(exist_ok=True)
    with ProcessPoolExecutor(a.workers) as pool:
        for scale in a.scales:
            log = []
            search = Search(pool, scale, log)
            plans = {}
            for name, tune in (("fixed_tuned", tune_fixed), ("actuated", tune_actuated)):
                value, plans[name] = tune(search)
                print(scale, name, round(value, 1), plans[name], flush=True)
            (folder / f"plans_{scale}.json").write_text(json.dumps(plans, indent=1) + "\n")
            with open(folder / f"trials_{scale}.csv", "w", newline="") as f:
                w = csv.DictWriter(f, ["scale", "delay_s", "plan"])
                w.writeheader()
                w.writerows(log)


if __name__ == "__main__":
    main()
