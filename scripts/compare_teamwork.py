"""Final comparison of `sensors_ai` with every other signal strategy, on seeds 1-30.

Run once, after all training runs are finished and chosen (docs/sensors-plus-ai-design.md).
Seeds 1-10 of the older strategies come from results/runs.csv. The headline AI is the training run
with the best validation ratio, a choice made without these seeds.

Writes, in results/sensors_ai/: runs.csv (one row per run), summary.csv (averages) and
differences.csv (seed-by-seed differences with 95% intervals).

Where an AI leaves a traffic level to the sensors, its runs are the sensors' runs and are copied
(tests/test_teamwork.py checks that they are identical).

Usage: python scripts/compare_teamwork.py [--levels 1.2 1.4] [--workers 4]
It saves as it goes. Start it again to continue where it stopped.
"""
import fast  # noqa: F401  (must come first)

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from statistics import mean

import teamwork
from common import DEMAND_LEVELS, ENTRIES, ROOT
from compare import plan_for
from report import interval as raw_interval
from simulate import score, simulate

FOLDER = ROOT / "results" / "sensors_ai"
SEEDS = range(1, 31)
OLD = ["fixed", "fixed_tuned", "actuated"]
AI_RUNS = [1, 2, 3, 4]  # run 4 learned from the examples of runs 1 to 3 as well
NEW = [*(f"ai_run{r}" for r in AI_RUNS), "static_run1"]
MEASURES = ["all_delay_s", "car_delay_s", "bus_delay_s", "score_s", "unfinished",
            *(f"delay_{name}_s" for name in ENTRIES)]
FIELDS = ["strategy", "scale", "seed", "ended_early", "held", *MEASURES]


def interval(gaps):
    """Mean and 95% interval; zero width when an AI leaves the level to the sensors."""
    return tuple(float(x) for x in raw_interval(gaps))


def run(case):
    strategy, scale, seed = case
    early = held = 0.0
    if strategy in OLD:
        result = simulate(scale, seed, plan_for(strategy, scale))
    else:
        brain = teamwork.Brain.load(FOLDER / f"{strategy}.npz")
        result, early, held = teamwork.run(scale, seed, brain)
    row = {"strategy": strategy, "ended_early": round(early, 4), "held": round(held, 4),
           **result, "score_s": score(result, 0)}
    return {k: row[k] for k in FIELDS}


def key(row):
    return row["strategy"], float(row["scale"]), int(row["seed"])


def headline():
    """The AI run with the best validation ratio over all levels."""
    def ratio(name):
        with open(FOLDER / f"{name}_training.csv") as f:
            rows = [r for r in csv.DictReader(f)]
        plan = teamwork.Brain.load(FOLDER / f"{name}.npz").plan
        best = [min([float(r["ratio"]) for r in rows if float(r["level"]) == x
                     and float(r["ratio"]) + float(r["error"]) < 1], default=1.0) if used else 1.0
                for x, used in zip(DEMAND_LEVELS, plan)]
        return mean(best)
    return min(NEW[:len(AI_RUNS)], key=ratio)


def save(name, rows):
    with open(FOLDER / name, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=os.cpu_count())
    p.add_argument("--levels", type=float, nargs="+", choices=DEMAND_LEVELS, default=DEMAND_LEVELS)
    a = p.parse_args()
    done = {}
    with open(ROOT / "results" / "runs.csv") as f:
        for r in csv.DictReader(f):
            if r["strategy"] in OLD and r["bus_priority"] == "0" and float(r["guess_factor"]) == 1:
                done[key(r)] = {"ended_early": 0.0, "held": 0.0,
                                **{k: r[k] for k in FIELDS if k in r}}
    target = FOLDER / "runs.csv"
    if target.exists():
        with open(target) as f:
            done.update({key(r): r for r in csv.DictReader(f)})
    cases = [(s, d, k) for d in reversed(DEMAND_LEVELS) for k in SEEDS for s in [*OLD, *NEW]]
    plans = {s: teamwork.Brain.load(FOLDER / f"{s}.npz").plan for s in NEW}
    same = lambda c: c[0] in NEW and plans[c[0]][DEMAND_LEVELS.index(c[1])] is None

    def copy():
        for c in cases:
            sensors = done.get(("actuated", *c[1:]))
            if c not in done and same(c) and sensors:
                done[c] = {**sensors, "strategy": c[0]}

    with ProcessPoolExecutor(a.workers) as pool:
        waiting = [pool.submit(run, c) for c in cases
                   if c not in done and c[1] in a.levels and not same(c)]
        for n, f in enumerate(as_completed(waiting), 1):
            if f.exception():
                pool.shutdown(cancel_futures=True)
                raise f.exception()
            done[key(f.result())] = f.result()
            if n % 10 == 0 or n == len(waiting):
                copy()
                save("runs.csv", [done[c] for c in cases if c in done])
                print(f"{n} of {len(waiting)} new runs", flush=True)

    copy()
    save("runs.csv", [done[c] for c in cases if c in done])
    if any(c not in done for c in cases):
        print("other levels are still missing, so there is no summary yet")
        return
    best = headline()
    value = lambda s, d, k, m: float(done[s, d, k][m])
    summary = [{"strategy": s, "headline": int(s == best), "scale": d,
                "locked_runs": sum(value(s, d, k, "unfinished") > 0 for k in SEEDS),
                **{m: round(mean(value(s, d, k, m) for k in SEEDS), 3)
                   for m in ["ended_early", "held", *MEASURES] if m != "unfinished"}}
               for d in DEMAND_LEVELS for s in [*OLD, *NEW]]
    save("summary.csv", summary)
    pairs = [(s, o) for s in NEW for o in OLD] + [(s, "static_run1") for s in NEW[:-1]]
    differences = []
    for d in DEMAND_LEVELS:
        for s, o in pairs:
            row = {"strategy": s, "headline": int(s == best), "minus": o, "scale": d}
            for m in ["all_delay_s", "score_s", "bus_delay_s"]:
                gaps = [value(s, d, k, m) - value(o, d, k, m) for k in SEEDS]
                row[m], row[f"{m}_low"], row[f"{m}_high"] = interval(gaps)
            row["percent"] = round(100 * row["all_delay_s"]
                                   / mean(value(o, d, k, "all_delay_s") for k in SEEDS), 1)
            differences.append(row)
    save("differences.csv", differences)
    print("headline", best)


if __name__ == "__main__":
    main()
