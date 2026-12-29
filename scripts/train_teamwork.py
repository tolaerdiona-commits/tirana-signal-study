"""Train the `sensors_ai` policy, or its control experiment `static`, by evolution strategies.

Each round tries 16 random changes to the policy, each one forwards and backwards on the same
traffic, and moves towards the changes that lowered `simulate.score`. The rounds cover all eight
traffic levels equally. Training seeds start at 1,000,000 x run number. Every 10 rounds the
policy plays validation seeds 101-104 at every level, and the best checkpoint is kept.
Comparison seeds (1-30) are never used here.

Usage: python scripts/train_teamwork.py --run 1 [--kind static] [--rounds 120] [--workers 4]
It saves after every round. Start the same command again to continue where it stopped.
"""
import fast  # noqa: F401  (must come first)

import argparse
import csv
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

import teamwork
from common import DEMAND_LEVELS, ROOT
from compare import plan_for
from simulate import score, simulate

FOLDER = ROOT / "results" / "sensors_ai"
PAIRS = 16
SPREAD = 0.08        # size of the random changes
STEP = 0.02          # Adam step
WORST = 3.0          # a jammed run counts as at most three times the sensors' score
PATIENCE = 400       # a training run counts as jammed after this many seconds without an arrival
VALIDATION_SEEDS = [101, 102, 103, 104]
CHECK_EVERY = 10


def play(job):
    kind, weights, scale, seed, *patience = job
    if weights is None:
        return score(simulate(scale, seed, plan_for("actuated", scale)), 0), 0.0
    try:
        result, changed = teamwork.run(scale, seed, weights, kind, patience=PATIENCE if patience else None)
    except teamwork.Locked:
        return float("inf"), 0.0
    return score(result, 0), changed


def play_all(pool, jobs):
    """Results in order. Heavy traffic runs first, so that no worker is left with it last."""
    futures = {pool.submit(play, jobs[i]): i
               for i in sorted(range(len(jobs)), key=lambda i: -jobs[i][2])}
    out = [None] * len(jobs)
    for f in as_completed(futures):
        out[futures[f]] = f.result()
    return np.array(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--kind", choices=list(teamwork.SHAPE), default="ai")
    p.add_argument("--rounds", type=int, default=120)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = f"{a.kind}_run{a.run}"
    state_file, log_file = FOLDER / f"{name}_state.npz", FOLDER / f"{name}_training.csv"
    cases = [(x, s) for x in DEMAND_LEVELS for s in VALIDATION_SEEDS]
    size = int(np.prod(teamwork.SHAPE[a.kind]))

    with ProcessPoolExecutor(a.workers) as pool:
        base_file = FOLDER / "validation_sensors.json"
        if not base_file.exists():
            values = play_all(pool, [(a.kind, None, *c) for c in cases])[:, 0]
            base_file.write_text(json.dumps(dict(zip([f"{x}/{s}" for x, s in cases],
                                                     values.tolist())), indent=1) + "\n")
        base = np.array(list(json.loads(base_file.read_text()).values()))
        level_mean = dict(zip(DEMAND_LEVELS, base.reshape(len(DEMAND_LEVELS), -1).mean(1)))

        def validate(weights):
            out = play_all(pool, [(a.kind, weights, *c) for c in cases])
            by_level = (out[:, 0] / base).reshape(len(DEMAND_LEVELS), -1).mean(1)
            return by_level, float(out[:, 1].mean())

        weights, best_weights = np.zeros(size), np.zeros(size)
        first, second, done, best, history = np.zeros(size), np.zeros(size), 0, 1.0, []
        if state_file.exists():
            with np.load(state_file) as f:
                weights, best_weights, first, second = (f[k] for k in (
                    "weights", "best_weights", "first", "second"))
                done, best = int(f["done"]), float(f["best"])
            with open(log_file) as f:
                history = list(csv.DictReader(f))[:done]
            print(f"continuing after round {done}, best {best:.4f}", flush=True)

        for k in range(done, a.rounds):
            started = time.time()
            rng = np.random.default_rng([a.run, k])
            tries = rng.normal(size=(PAIRS, size))
            levels = rng.permutation([DEMAND_LEVELS[i % len(DEMAND_LEVELS)] for i in range(PAIRS)])
            jobs = [(a.kind, weights + sign * SPREAD * tries[i], float(levels[i]),
                     1_000_000 * a.run + 1000 * k + i, "stop if locked") for sign in (1, -1) for i in range(PAIRS)]
            values = play_all(pool, jobs)[:, 0]
            ratio = np.minimum(values / [level_mean[j[2]] for j in jobs], WORST).reshape(2, -1)
            gain = ratio[0] - ratio[1]
            slope = (gain / (gain.std() + 1e-8)) @ tries / PAIRS
            first = 0.9 * first + 0.1 * slope
            second = 0.99 * second + 0.01 * slope ** 2
            weights = weights - STEP * (first / (1 - 0.9 ** (k + 1))) / (
                np.sqrt(second / (1 - 0.99 ** (k + 1))) + 1e-8)
            row = {"round": k + 1, "training_ratio": round(float(ratio.mean()), 4),
                   "validation_ratio": "", "greens_changed": "",
                   **{f"ratio_{x}": "" for x in DEMAND_LEVELS}}
            if (k + 1) % CHECK_EVERY == 0:
                by_level, changed = validate(weights)
                row["validation_ratio"] = round(float(by_level.mean()), 4)
                row["greens_changed"] = round(changed, 3)
                row.update({f"ratio_{x}": round(float(v), 4)
                            for x, v in zip(DEMAND_LEVELS, by_level)})
                if by_level.mean() < best:
                    best, best_weights = float(by_level.mean()), weights.copy()
                    np.save(FOLDER / f"{name}.npy", weights)
            history.append(row)
            with open(log_file, "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)
            temporary = FOLDER / f"{name}_saving.npz"
            np.savez(temporary, weights=weights, best_weights=best_weights, first=first,
                     second=second, done=k + 1, best=best)
            os.replace(temporary, state_file)
            print(f"{name} round {k + 1}/{a.rounds} {time.time() - started:.0f}s training "
                  f"{row['training_ratio']} validation {row['validation_ratio']} "
                  f"best {best:.4f}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
