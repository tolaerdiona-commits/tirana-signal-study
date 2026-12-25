"""Summarise results/runs.csv into results/summary.csv and results/differences.csv.

Differences are paired by seed, because every strategy meets the same vehicles. The 95%
interval uses Student's t over seeds.
"""
import csv
from collections import defaultdict
from statistics import mean, stdev

from scipy.stats import t as student

from common import ROOT

RESULTS = ROOT / "results"
METRICS = ["car_delay_s", "car_travel_time_s", "bus_delay_s", "all_delay_s", "mean_queued_veh",
           "max_waiting_to_enter"]
PAIRS = [("fixed_tuned", "fixed"), ("actuated", "fixed"), ("actuated", "fixed_tuned"),
         ("rl_one_junction", "fixed_tuned"), ("rl_one_junction", "actuated")]


def interval(values):
    half = student.ppf(0.975, len(values) - 1) * stdev(values) / len(values) ** 0.5
    return round(mean(values), 1), round(mean(values) - half, 1), round(mean(values) + half, 1)


def save(name, rows):
    with open(RESULTS / name, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    groups = defaultdict(dict)
    with open(RESULTS / "runs.csv") as f:
        for r in csv.DictReader(f):
            groups[float(r["guess_factor"]), float(r["scale"]), r["strategy"]][int(r["seed"])] = r
    summary, differences = [], []
    for (factor, scale, strategy), runs in sorted(groups.items()):
        row = {"guess_factor": factor, "scale": scale, "strategy": strategy, "runs": len(runs)}
        for m in METRICS:
            row[m], row[f"{m}_low"], row[f"{m}_high"] = interval([float(r[m]) for r in runs.values()])
        summary.append(row)
    for factor, scale in sorted({k[:2] for k in groups}):
        for a, b in PAIRS:
            x, y = groups.get((factor, scale, a)), groups.get((factor, scale, b))
            if not x or not y:
                continue
            for m in ("all_delay_s", "car_delay_s", "bus_delay_s"):
                d, low, high = interval([float(x[s][m]) - float(y[s][m]) for s in x])
                base = mean(float(r[m]) for r in y.values())
                differences.append({
                    "guess_factor": factor, "scale": scale, "strategy": a, "compared_with": b,
                    "metric": m, "difference_s": d, "low_s": low, "high_s": high,
                    "difference_pct": round(100 * d / base, 1)})
    save("summary.csv", summary)
    save("differences.csv", differences)


if __name__ == "__main__":
    main()
