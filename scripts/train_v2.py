"""Train version 2 of `sensors_ai` (docs/sensors-plus-ai-v2-design.md).

Round 1 plays training traffic with the sensors alone, later rounds with the networks so far and the
margins that practice_v2.py chose for them, on half as many runs. Each round
collects lessons (lookahead.Lessons), then fits five networks to all of them. Training seeds start at
100,000,000 x run number.

Usage: python scripts/train_v2.py --run 1 [--rounds 2] [--runs-per-level 12]
It saves as it goes. Start the same command again to continue where it stopped.
"""
import fast

import argparse
import os
import pickle
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import lookahead
import teamwork
from common import DEMAND_LEVELS, ROOT
from train_teamwork import MEMBERS, OLDER, fit_one, play_all

LEVELS = [x for x in DEMAND_LEVELS if x <= 1.0]     # above that the sensors run alone
MARGIN = 0.1        # how sure the networks must be while they collect lessons


def collect(job):
    scale, seed, brain, file = job
    if not file.exists():
        rows = lookahead.Lessons(scale, seed).learn(brain)
        part = file.with_suffix(".part")
        part.write_bytes(pickle.dumps(rows))
        part.rename(file)
    return pickle.loads(file.read_bytes())


def fit(pool, rounds, seed):
    seen, value, weight, group, scale = [], [], [], [], []
    for age, lots in enumerate(reversed(rounds)):
        for x, run_seed, rows in lots:
            seen.append(np.array([r[0] for r in rows], float))
            value.append(np.array([r[2] for r in rows]))
            weight.append(np.full(len(rows), OLDER ** age))
            group.append(np.full(len(rows), run_seed))
            scale.append(np.full(len(rows), x))
    seen, value, weight, group, scale = map(np.concatenate, (seen, value, weight, group, scale))
    for x in np.unique(scale):
        value[scale == x] /= value[scale == x].std()
    value = np.clip(value, -3, 3)
    fitted = list(pool.map(fit_one, [(seen, value, weight, group, [seed, i])
                                     for i in range(MEMBERS)]))
    return [n for n, _ in fitted if n is not None], float(np.mean([e for _, e in fitted])), len(value)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--runs-per-level", type=int, default=16)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    if not fast.FAST:
        raise SystemExit("training needs libsumo; see docs/sensors-plus-ai.md")
    work = ROOT / "work" / f"v2_run{a.run}"
    work.mkdir(parents=True, exist_ok=True)
    lookahead.FOLDER.mkdir(parents=True, exist_ok=True)
    started, rounds, brain = time.time(), [], teamwork.Brain()
    with ProcessPoolExecutor(a.workers) as pool:
        for k in range(1, a.rounds + 1):
            jobs = [(x, 100_000_000 * a.run + 10_000 * k + 100 * n + i, brain,
                     work / f"round{k}_{x}_{i}.pickle")
                    for n, x in enumerate(LEVELS)
                    for i in range(a.runs_per_level if k == 1 else a.runs_per_level // 2)]
            rounds.append([(j[0], j[1], rows) for j, (rows, _) in
                           zip(jobs, play_all(pool, collect, jobs))])
            file = lookahead.FOLDER / f"networks_run{a.run}_round{k}.npz"
            if not file.exists():
                group, explained, count = fit(pool, rounds, 1000 * a.run + k)
                teamwork.Brain("ai", [group], [(0, MARGIN)] * len(DEMAND_LEVELS)).save(file)
                print(f"round {k}: {count} lessons, networks explain {explained:.3f} of unseen runs, "
                      f"{time.time() - started:.0f} s", flush=True)
            chosen = lookahead.FOLDER / f"chosen_after_round{k}.npz"     # margins from practice
            brain = teamwork.Brain.load(chosen if chosen.exists() else file)


if __name__ == "__main__":
    main()
