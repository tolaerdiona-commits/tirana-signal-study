"""Summarise results/runs.csv into results/summary.csv and results/differences.csv.

Differences are paired by seed, because every strategy meets the same vehicles. The 95%
interval uses Student's t over seeds. `locked_runs` counts runs where traffic seized up and
never cleared: their delay is only a lower bound, so averages that include them are too.
"""
import csv
from collections import defaultdict
from statistics import mean, stdev

from scipy.stats import t as student

from common import ENTRIES, ROOT, outside_rl_training

RESULTS = ROOT / "results"
METRICS = ["car_delay_s", "car_travel_time_s", "bus_delay_s", "all_delay_s", "mean_queued_veh",
           "max_waiting_to_enter", "score_s", *(f"delay_{name}_s" for name in ENTRIES)]
COMPARED = ["all_delay_s", "car_delay_s", "bus_delay_s", "score_s",
            *(f"delay_{name}_s" for name in ENTRIES)]
# (strategy, bus priority) against (strategy, bus priority)
PAIRS = [(("fixed_tuned", 0), ("fixed", 0)), (("actuated", 0), ("fixed", 0)),
         (("actuated", 0), ("fixed_tuned", 0)), (("rl_one_junction", 0), ("fixed_tuned", 0)),
         (("rl_one_junction", 0), ("actuated", 0)), (("actuated", 1), ("actuated", 0)),
         (("rl_one_junction", 1), ("rl_one_junction", 0)),
         (("rl_one_junction", 1), ("actuated", 1)), (("rl_corridor", 0), ("fixed_tuned", 0)),
         (("rl_corridor", 0), ("actuated", 0)), (("rl_corridor", 0), ("rl_one_junction", 0))]


def interval(values):
    half = student.ppf(0.975, len(values) - 1) * stdev(values) / len(values) ** 0.5
    return round(mean(values), 1), round(mean(values) - half, 1), round(mean(values) + half, 1)


def locked(*groups):
    return sum(int(r["unfinished"]) > 0 for runs in groups for r in runs.values())


def save(name, rows):
    with open(RESULTS / name, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    groups = defaultdict(dict)
    with open(RESULTS / "runs.csv") as f:
        for r in csv.DictReader(f):
            groups[float(r["guess_factor"]), float(r["scale"]), r["strategy"],
                   int(r["bus_priority"])][int(r["seed"])] = r
    summary, differences = [], []
    for (factor, scale, strategy, bus_priority), runs in sorted(groups.items()):
        row = {"guess_factor": factor, "scale": scale, "strategy": strategy,
               "bus_priority": bus_priority, "runs": len(runs),
               "outside_training": outside_rl_training(strategy, scale),
               "locked_runs": locked(runs)}
        for m in METRICS:
            row[m], row[f"{m}_low"], row[f"{m}_high"] = interval([float(r[m]) for r in runs.values()])
        summary.append(row)
    for factor, scale in sorted({k[:2] for k in groups}):
        for a, b in PAIRS:
            x, y = groups.get((factor, scale, *a)), groups.get((factor, scale, *b))
            if not x or not y:
                continue
            for m in COMPARED:
                if m == "score_s" and a[1] != b[1]:
                    continue  # the score is defined differently with bus priority
                d, low, high = interval([float(x[s][m]) - float(y[s][m]) for s in x])
                base = mean(float(r[m]) for r in y.values())
                differences.append({
                    "guess_factor": factor, "scale": scale, "strategy": a[0], "bus_priority": a[1],
                    "compared_with": b[0], "compared_bus_priority": b[1],
                    "outside_training": outside_rl_training(a[0], scale),
                    "metric": m, "difference_s": d, "low_s": low, "high_s": high,
                    "difference_pct": round(100 * d / base, 1), "locked_runs": locked(x, y)})
    save("summary.csv", summary)
    save("differences.csv", differences)


if __name__ == "__main__":
    main()
