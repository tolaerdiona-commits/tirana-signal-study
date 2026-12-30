"""Final test of version 2 of `sensors_ai`, on seeds 1001-1030, which nothing else has used.

Run once, after chosen.npz is fixed (docs/sensors-plus-ai-v2-design.md). Strategies: ordinary timers,
tuned timers, sensors, version 1 (ai_run1) and version 2. Levels that an AI leaves to the sensors are
copies of the sensors' runs.

Writes runs.csv, summary.csv and differences.csv in results/sensors_ai_v2/.
Usage: python scripts/compare_v2.py [--levels 0.4 0.5]
It saves as it goes. Start it again to continue where it stopped.
"""
import fast  # noqa: F401  (must come first)

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from statistics import mean

import compare_teamwork
import lookahead
import teamwork
from common import DEMAND_LEVELS
from compare import plan_for
from compare_teamwork import FIELDS, MEASURES, OLD, interval, key
from simulate import score, simulate

SEEDS = range(1001, 1031)
AI = {"ai_v1": compare_teamwork.FOLDER / "ai_run1.npz", "ai_v2": lookahead.FOLDER / "chosen.npz"}
STRATEGIES = [*OLD, *AI]


def run(case):
    strategy, scale, seed = case
    early = held = 0.0
    if strategy in OLD:
        result = simulate(scale, seed, plan_for(strategy, scale))
    else:
        result, early, held = teamwork.run(scale, seed, teamwork.Brain.load(AI[strategy]))
    row = {"strategy": strategy, "ended_early": round(early, 4), "held": round(held, 4),
           **result, "score_s": score(result, 0)}
    return {k: row[k] for k in FIELDS}


def save(name, rows):
    with open(lookahead.FOLDER / name, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=os.cpu_count())
    p.add_argument("--levels", type=float, nargs="+", choices=DEMAND_LEVELS, default=DEMAND_LEVELS)
    a = p.parse_args()
    done, target = {}, lookahead.FOLDER / "runs.csv"
    if target.exists():
        with open(target) as f:
            done = {key(r): r for r in csv.DictReader(f)}
    plans = {s: teamwork.Brain.load(file).plan for s, file in AI.items()}
    cases = [(s, d, k) for d in reversed(DEMAND_LEVELS) for k in SEEDS for s in STRATEGIES]
    same = {c for c in cases if c[0] in AI and plans[c[0]][DEMAND_LEVELS.index(c[1])] is None}

    def store():
        for c in same:
            if c not in done and ("actuated", *c[1:]) in done:
                done[c] = {**done["actuated", *c[1:]], "strategy": c[0]}
        if done:
            save("runs.csv", [done[c] for c in cases if c in done])

    with ProcessPoolExecutor(a.workers) as pool:
        waiting = [pool.submit(run, c) for c in cases
                   if c not in done and c not in same and c[1] in a.levels]
        for n, f in enumerate(as_completed(waiting), 1):
            if f.exception():
                pool.shutdown(cancel_futures=True)
                raise f.exception()
            done[key(f.result())] = f.result()
            if n % 10 == 0 or n == len(waiting):
                store()
                print(f"{n} of {len(waiting)}", flush=True)
    store()
    if any(c not in done for c in cases):
        print("other levels are still missing, so there is no summary yet")
        return
    value = lambda s, d, k, m: float(done[s, d, k][m])
    save("summary.csv", [
        {"strategy": s, "scale": d, "locked_runs": sum(value(s, d, k, "unfinished") > 0 for k in SEEDS),
         **{m: round(mean(value(s, d, k, m) for k in SEEDS), 3)
            for m in ["ended_early", "held", *MEASURES] if m != "unfinished"}}
        for d in DEMAND_LEVELS for s in STRATEGIES])
    rows = []
    for d in DEMAND_LEVELS:
        for s, o in [("ai_v2", o) for o in STRATEGIES[:-1]] + [("ai_v1", "actuated")]:
            row = {"strategy": s, "minus": o, "scale": d}
            for m in ["all_delay_s", "score_s", "bus_delay_s"]:
                row[m], row[f"{m}_low"], row[f"{m}_high"] = interval(
                    [value(s, d, k, m) - value(o, d, k, m) for k in SEEDS])
            row["percent"] = round(100 * row["all_delay_s"]
                                   / mean(value(o, d, k, "all_delay_s") for k in SEEDS), 1)
            rows.append(row)
    save("differences.csv", rows)


if __name__ == "__main__":
    main()
