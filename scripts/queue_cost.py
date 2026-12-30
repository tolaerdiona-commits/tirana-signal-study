"""Measure what one more vehicle in the corridor costs until the end of the peak.

Plays sensor-run traffic with a few random overrides, on seeds used for nothing else, and fits, for each
traffic level: cost still to come = a sum over entry roads of (vehicles from there x a) + (those
waiting outside x b), each times its weight in the shared score and the time left in the peak. The
number of cars still to come is known here and taken out of the comparison, because it would hide the
effect of the queue. Between 0 and 1 is allowed: at most, a vehicle delays one other vehicle for the
whole rest of the peak.

Up to level 0.6 no cost is used. Queues there do not last, and vehicles that are merely on their way
look like a queue to this fit.

Usage: python scripts/queue_cost.py [--runs 40]   (about 25 minutes on four cores)
"""
import fast

import argparse
import json
import os
import re
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import lookahead
import make_demand
from common import DEMAND_END, DEMAND_LEVELS, ENTRIES, ROOT
from teamwork import Brain

WORK = ROOT / "work" / "queue_cost"
LIGHT = 0.6
OVER = {x: 6500 if x < 0.8 else 8000 for x in DEMAND_LEVELS}
MIDDLE = np.r_[np.full(7, 0.05), np.full(7, 0.3)]     # where roads that never queue end up


class Recorder(lookahead.Watcher):
    def __init__(self, scale, seed):
        super().__init__(scale, seed)
        self.chance = self.rng.choice([0, 0.1, 0.25])
        self.log = []

    def probe(self, junction, quiet, rule, done):
        change = self.rng.random() < (self.chance if rule else self.chance / 12)
        return done != change

    def tick(self):
        super().tick()
        self.log.append(np.r_[self.inside, self.waiting])


def record(job):
    scale, seed = job
    file = WORK / f"{scale}_{seed}.npz"
    if not file.exists():
        r = Recorder(scale, seed)
        r.play(Brain())
        with tempfile.NamedTemporaryFile("r", suffix=".xml") as f:
            make_demand.write(f.name, scale, seed)
            due = np.zeros((DEMAND_END + 1, 7))
            ways = list(ENTRIES.values())
            for t, edge in re.findall(r'depart="([\d.]+)".*?edges="(\S+?)[ "]', f.read()):
                due[int(float(t)), ways.index(edge.split("#")[0])] += 1
        np.savez_compressed(file, log=np.array(r.log, np.int16), due=due.astype(np.int16),
                            weights=r.weights)
    with np.load(file) as f:
        return f["log"].astype(float), f["due"].astype(float), f["weights"]


def rows(run, over):
    log, due, w = run
    seconds = (log[:, :7] + log[:, 7:]) @ w
    to_come = seconds[::-1].cumsum()[::-1]
    seen, known, cost = [], [], []
    knots = np.arange(600, 9001, 1200)
    for t in range(600, min(over, len(log)), 60):
        when = [np.interp(t, knots, row) for row in np.eye(len(knots))]
        later = [due[max(a, t):a + 900].sum(0) if a + 900 > t else np.zeros(7)
                 for a in range(0, DEMAND_END, 900)]
        seen.append(np.r_[(log[t, :7] + log[t, 7:]) * w, log[t, 7:] * w] * (over - t))
        known.append(np.r_[when, np.ravel(later)])
        cost.append(to_come[t])
    return np.array(seen), np.array(known), np.array(cost)


def solve(seen, known, cost):
    """Least squares with coefficients from 0 to 1, after taking out what `known` explains."""
    out = np.linalg.pinv(known, rcond=1e-8)
    x, y = seen - known @ (out @ seen), cost - known @ (out @ cost)
    size = cost.var()
    g, q, b = x.T @ x / size + np.eye(14), x.T @ y / size + MIDDLE, np.zeros(14)
    for _ in range(5000):
        for i in range(14):
            b[i] = min(1, max(0, b[i] + (q[i] - g[i] @ b) / g[i, i]))
    return b, out @ (cost - seen @ b)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=40)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    if not fast.FAST:
        raise SystemExit("this needs libsumo; see docs/sensors-plus-ai.md")
    WORK.mkdir(parents=True, exist_ok=True)
    levels = [x for x in DEMAND_LEVELS if x > LIGHT]
    jobs = [(x, 50_000_000 + round(x * 1000) * 1000 + k) for x in reversed(levels)
            for k in range(a.runs)]
    with ProcessPoolExecutor(a.workers) as pool:
        runs = dict(zip(jobs, pool.map(record, jobs)))
    table = {}
    for x in levels:
        data = [rows(r, OVER[x]) for (level, _), r in runs.items() if level == x]
        group = np.repeat(range(len(data)), [len(d[2]) for d in data])
        seen, known, cost = map(np.concatenate, zip(*data))
        test = group % 4 == 0
        b, rest = solve(seen[~test], known[~test], cost[~test])
        miss = cost[test] - seen[test] @ b - known[test] @ rest
        fits = 1 - (miss ** 2).mean() / cost[test].var()
        b, _ = solve(seen, known, cost)
        table[str(x)] = {"over": OVER[x], "explained": round(float(fits), 3), "runs": len(data),
                         "cost": b.reshape(2, 7).round(3).tolist()}
        print(x, table[str(x)], flush=True)
    lookahead.FOLDER.mkdir(parents=True, exist_ok=True)
    lookahead.COSTS.write_text(json.dumps(table, indent=1) + "\n")


if __name__ == "__main__":
    main()
