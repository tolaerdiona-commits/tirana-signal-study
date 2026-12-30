"""Choose how version 2 is used at each traffic level, on practice seeds 401-412.

Tries several margins, the most careful first. A level keeps the best one if it beats the sensors by
more than one standard error. Otherwise, and always above level 1.0, the sensors run it alone.

Usage: python scripts/practice_v2.py networks_run1_round1.npz [more files]
Writes practice.csv and, if any level uses the AI, chosen.npz in results/sensors_ai_v2/.
"""
import fast  # noqa: F401  (must come first)

import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import lookahead
import teamwork
from common import DEMAND_LEVELS
from simulate import score, simulate
from compare import plan_for
from train_teamwork import play_all
from train_v2 import LEVELS

SEEDS = range(401, 413)
MARGINS = [0.2, 0.12, 0.07, 0.04, 0.02]
HOPELESS = 1.03
FIELDS = ["file", "margin", "level", "ratio", "error", "delay_ratio", "bus_ratio", "ended_early",
          "held"]


def play(job):
    scale, seed, brain = job
    if brain is None:
        r, early, held = simulate(scale, seed, plan_for("actuated", scale)), 0.0, 0.0
    else:
        r, early, held = teamwork.run(scale, seed, brain)
    return score(r, 0), r["all_delay_s"], r["bus_delay_s"], early, held


def main():
    files, rows = sys.argv[1:], []
    groups = [teamwork.Brain.load(lookahead.FOLDER / f).groups[0] for f in files]
    best, plan = [1.0] * len(DEMAND_LEVELS), [None] * len(DEMAND_LEVELS)
    known, old = {}, lookahead.FOLDER / "practice.csv"
    if old.exists():        # files that were practised before are not played again
        with open(old) as f:
            for row in csv.DictReader(f):
                known.setdefault(row["file"], []).append(row)

    def consider(g, row):
        n, mean = DEMAND_LEVELS.index(float(row["level"])), float(row["ratio"])
        if mean + float(row["error"]) < 1 and mean < best[n]:
            best[n], plan[n] = mean, (g, float(row["margin"]))
        rows.append(row)

    with ProcessPoolExecutor(os.cpu_count()) as pool:
        base_file = lookahead.FOLDER / "practice_sensors.json"
        if base_file.exists():
            base = np.array(json.loads(base_file.read_text()))
        else:
            base = np.array(play_all(pool, play, [(x, s, None) for x in LEVELS for s in SEEDS])
                            ).reshape(len(LEVELS), len(SEEDS), -1)
            base_file.write_text(json.dumps(base.tolist()) + "\n")
        for g, file in enumerate(files):
            for row in known.get(file, []):
                consider(g, row)
            trying = [] if file in known else list(LEVELS)
            for margin in MARGINS if trying else []:
                test = teamwork.Brain("ai", [groups[g]], [(0, margin)] * len(DEMAND_LEVELS))
                out = np.array(play_all(pool, play, [(x, s, test) for x in trying for s in SEEDS])
                               ).reshape(len(trying), len(SEEDS), -1)
                for x, played in zip(list(trying), out):
                    was = base[LEVELS.index(x)]
                    r = played[:, 0] / was[:, 0]
                    mean, error = float(r.mean()), float(r.std(ddof=1) / len(r) ** 0.5)
                    consider(g, dict(zip(FIELDS, [
                        file, margin, x, round(mean, 4), round(error, 4),
                        *(round(float(played[:, k].mean() / was[:, k].mean()), 4) for k in (1, 2)),
                        *(round(float(played[:, k].mean()), 3) for k in (3, 4))])))
                    print(*rows[-1].values(), flush=True)
                    if mean > HOPELESS:
                        trying.remove(x)
                if not trying:
                    break
    with open(lookahead.FOLDER / "practice.csv", "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print("plan", plan, "ratios", np.round(best, 3))
    if any(plan):
        teamwork.Brain("ai", groups, plan).save(lookahead.FOLDER / "chosen.npz")


if __name__ == "__main__":
    main()
