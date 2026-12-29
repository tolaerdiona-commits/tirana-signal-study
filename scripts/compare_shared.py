"""Compare the three `rl_shared` training runs with tuned sensor-based signals on seeds 1-10.

Run only after all three runs are trained and their margins chosen. Sensor-based results come
from results/runs.csv (compare.py). Writes results/rl_shared_runs.csv, one row per run, and
results/rl_shared_summary.csv.
"""
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import shared
from common import DEMAND_LEVELS, ROOT
from compare import SEEDS
from report import interval
from signals import STAGES
from simulate import score

RESULTS = ROOT / "results"
TRAINING_RUNS = [1, 2, 3]
DELAYS = ["all_delay_s", "bus_delay_s", "delay_bajram_curri_west_s"]


def run(case):
    training_run, scale, seed, margin = case
    networks = {j: str(RESULTS / "rl" / f"shared_run{training_run}_{j}.npz") for j in STAGES}
    result, rates = shared.run(scale, seed, networks, margin)
    return {"strategy": "rl_shared", "training_run": training_run, "margin": margin, **result,
            "score_s": score(result, 0), **{f"override_{j}": r for j, r in rates.items()}}


def save(name, rows):
    with open(RESULTS / name, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    margins = {r: json.loads((RESULTS / "rl" / f"shared_run{r}.json").read_text())["margin"]
               for r in TRAINING_RUNS}
    with open(RESULTS / "runs.csv") as f:
        sensors = {(float(r["scale"]), int(r["seed"])): r for r in csv.DictReader(f)
                   if r["strategy"] == "actuated" and r["bus_priority"] == "0"
                   and float(r["guess_factor"]) == 1}
    missing = [(d, k) for d in DEMAND_LEVELS for k in SEEDS if (d, k) not in sensors]
    if missing:
        raise SystemExit(f"run compare.py first: no sensor-based result for {missing[:5]}")
    cases = [(r, d, k, margins[r]) for r in TRAINING_RUNS for d in DEMAND_LEVELS for k in SEEDS]
    with ProcessPoolExecutor(12) as pool:
        rows = list(pool.map(run, cases))
    save("rl_shared_runs.csv", rows)

    summary = []
    for scale in DEMAND_LEVELS:
        by_run = {r: {x["seed"]: x for x in rows
                      if x["training_run"] == r and x["scale"] == scale} for r in TRAINING_RUNS}
        base = {k: sensors[scale, k] for k in SEEDS}
        for label, chosen in [*((str(r), [r]) for r in TRAINING_RUNS), ("mean", TRAINING_RUNS)]:
            row = {"scale": scale, "training_run": label,
                   "locked_runs": sum(by_run[r][k]["unfinished"] > 0
                                      for r in chosen for k in SEEDS),
                   "sensor_locked_runs": sum(int(base[k]["unfinished"]) > 0 for k in SEEDS),
                   "override_share": round(mean(
                       by_run[r][k][f"override_{j}"]
                       for r in chosen for k in SEEDS for j in STAGES), 4)}
            for m in DELAYS:
                ours = {k: mean(by_run[r][k][m] for r in chosen) for k in SEEDS}
                theirs = {k: float(base[k][m]) for k in SEEDS}
                row[m] = round(mean(ours.values()), 1)
                row[f"sensor_{m}"] = round(mean(theirs.values()), 1)
                row[f"diff_{m}"], row[f"diff_{m}_low"], row[f"diff_{m}_high"] = interval(
                    [ours[k] - theirs[k] for k in SEEDS])
            summary.append(row)
    save("rl_shared_summary.csv", summary)
    print(f"{len(rows)} runs written")


if __name__ == "__main__":
    main()
