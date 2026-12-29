"""Train the `rl_shared` agents. Uses only training seeds and validation seeds 101-104.

Usage: python scripts/train_shared.py --run 1            # and --run 2, --run 3
       python scripts/train_shared.py --run 9 --pilot --rounds 30 --out DIR
"""
import argparse
import csv
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import dqn
import shared
from common import ROOT
from compare import plan_for
from signals import STAGES
from simulate import score, simulate
from train_rl import BATCH, RATE, TRAINING_LEVELS, VALIDATION, WORKERS

MEMORY = 300_000
CHECK_MARGIN = 0.01
MARGINS = [0.0, 0.003, 0.01, 0.03, 0.1]


class Memory:
    """The latest MEMORY decisions of one agent."""

    def __init__(self, inputs):
        self.arrays = [np.zeros((MEMORY, inputs), np.float32), np.zeros(MEMORY, np.int64),
                       np.zeros(MEMORY, np.float32), np.zeros(MEMORY, np.float32),
                       np.zeros((MEMORY, inputs), np.float32)]
        self.size, self.next = 0, 0

    def add(self, new):
        n = len(new[1])
        where = np.arange(self.next, self.next + n) % MEMORY
        for array, values in zip(self.arrays, new):
            array[where] = values
        self.next, self.size = (self.next + n) % MEMORY, min(MEMORY, self.size + n)


def reference(case):
    scale, seed = case
    return score(simulate(scale, seed, plan_for("actuated", scale)), 0)


def evaluate(job):
    paths, margin, scale, seed = job
    result, rates = shared.run(scale, seed, paths, margin)
    return score(result, 0), sum(rates.values()) / len(rates)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--rounds", type=int, default=120)
    p.add_argument("--pilot", action="store_true")
    p.add_argument("--out", type=Path, default=ROOT / "results" / "rl")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"shared_run{a.run}"
    first_seed = 100_000 * a.run
    rng = np.random.default_rng(first_seed)
    learners = {j: dqn.Learner(shared.input_size(j), 2, first_seed + i, dtype=np.float32)
                for i, j in enumerate(STAGES)}
    memory = {j: Memory(shared.input_size(j)) for j in STAGES}
    latest = {j: str(a.out / f"{name}_{j}_latest.npz") for j in STAGES}
    chosen = {j: str(a.out / f"{name}_{j}.npz") for j in STAGES}
    cases = [(x, s) for x in VALIDATION["levels"] for s in VALIDATION["seeds"]]
    check = 0.0 if a.pilot else CHECK_MARGIN
    history, best, started = [], None, time.time()

    with ProcessPoolExecutor(WORKERS) as pool:
        base = np.array(list(pool.map(reference, cases)))

        def validate(margin):
            """(mean ratio to sensor-based, mean share overridden) of the latest networks."""
            for j, learner in learners.items():
                learner.online.save(latest[j])
            out = np.array(list(pool.map(evaluate, [(latest, margin, *c) for c in cases])))
            shape = len(VALIDATION["levels"]), -1
            ratio = (out[:, 0] / base).reshape(shape).mean(1).mean()
            return float(ratio), float(out[:, 1].mean())

        ratio, overrides = validate(0.0)
        print(f"round 0 (untrained) ratio {ratio:.3f} overrides {overrides:.3f}", flush=True)
        for k in range(a.rounds):
            explore = max(0.05, 1 - k / (0.4 * a.rounds))
            networks = {j: x.online for j, x in learners.items()}
            jobs = [(networks, rng.uniform(*TRAINING_LEVELS), first_seed + k * WORKERS + i,
                     explore) for i in range(WORKERS)]
            played = list(pool.map(shared.episode, jobs))
            row = {"round": k + 1, "explore": round(explore, 3)}
            for n, (j, learner) in enumerate(learners.items()):
                for episode in played:
                    memory[j].add(episode[n])
                learner.rate = RATE[0] + (RATE[1] - RATE[0]) * k / a.rounds
                updates = sum(len(e[n][1]) for e in played)
                picks = rng.integers(0, memory[j].size, (updates, BATCH))
                error = np.mean([learner.learn([x[i] for x in memory[j].arrays]) for i in picks])
                row[f"td_error_{j}"] = round(float(error), 4)
            row["validation_ratio"], row["override_share"] = "", ""
            if (k + 1) % VALIDATION["every"] == 0:
                ratio, overrides = validate(check)
                row["validation_ratio"] = round(ratio, 3)
                row["override_share"] = round(overrides, 4)
                print(f"round {k + 1} {time.time() - started:.0f}s ratio {ratio:.3f} "
                      f"overrides {overrides:.3f}", flush=True)
                if best is None or ratio < best[0]:
                    best = ratio, k + 1
                    for j, learner in learners.items():
                        learner.online.save(chosen[j])
            history.append(row)
            with open(a.out / f"{name}_training.csv", "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)

        if not a.pilot:
            tried = {}
            for margin in MARGINS:
                jobs = [(chosen, margin, *c) for c in cases]
                out = np.array(list(pool.map(evaluate, jobs)))
                shape = len(VALIDATION["levels"]), -1
                tried[margin] = float((out[:, 0] / base).reshape(shape).mean(1).mean())
                print(f"margin {margin} ratio {tried[margin]:.3f}", flush=True)
            margin = min(tried, key=tried.get)
            (a.out / f"{name}.json").write_text(json.dumps(
                {"round": best[1], "margin": margin, "validation_ratio": round(tried[margin], 4),
                 "ratio_by_margin": tried}, indent=1) + "\n")
    for path in latest.values():
        Path(path).unlink(missing_ok=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
