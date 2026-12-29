"""Compare the signal strategies on the same vehicles and write results/runs.csv.

Main comparison: every strategy, demand level and seed 1-10, and again with bus priority for
the strategies that can sense buses.
Sensitivity: the volumes that are guesses are cut or raised by 25% (guess_factor), with
the signal plans left as tuned.

Repeats: every training run of the corridor agents, on the main comparison's levels and seeds,
written to results/rl_repeats.csv. `rl_corridor` in runs.csv is the training run with the best
validation ratio (seeds 101-104), a choice made without the comparison seeds.

Usage: python scripts/compare.py [--only rl_one_junction]
With --only, the rows of the named strategies are replaced and the others are kept.
"""
import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor

from common import DEMAND_LEVELS, ROOT, outside_rl_training
from signals import STAGES
from simulate import score, simulate

STRATEGIES = ["fixed", "fixed_tuned", "actuated", "rl_one_junction", "rl_corridor"]
# RL at one junction, actuated control at the other two
RL_AGENTS = {("rl_one_junction", 0): {"J3_elbasan": "results/rl/J3_elbasan_run3.npz"},
             ("rl_one_junction", 1): {"J3_elbasan": "results/rl/J3_elbasan_run4.npz"}}
CORRIDOR_RUNS = [1, 2, 3]
BUS_PRIORITY = ["actuated", "rl_one_junction"]  # strategies also run with bus priority
SEEDS = range(1, 11)
SENSITIVITY = {"factors": [0.75, 1.25], "levels": [0.5, 0.7, 1.0], "seeds": range(1, 6),
               "strategies": ["fixed_tuned", "actuated", "rl_one_junction", "rl_corridor"]}
INPUTS = "provisional"  # change only when guessed volumes are replaced


def corridor_agents(training_run):
    return {j: f"results/rl/corridor_run{training_run}_{j}.npz" for j in STAGES}


def best_corridor_run():
    """The training run whose best checkpoint had the lowest validation ratio."""
    def ratio(training_run):
        with open(ROOT / f"results/rl/corridor_run{training_run}_training.csv") as f:
            return min(float(r["validation_ratio"]) for r in csv.DictReader(f)
                       if r["validation_ratio"])
    return min(CORRIDOR_RUNS, key=ratio)


def plan_for(strategy, scale, bus_priority=0):
    """Signal plan of a strategy at a demand level (None is the untuned baseline)."""
    if strategy == "fixed":
        return None
    if strategy.startswith("rl"):
        if strategy == "rl_corridor":
            agents = corridor_agents(best_corridor_run())
        else:
            agents = RL_AGENTS[strategy, int(bus_priority)]
        return {**plan_for("actuated", scale, bus_priority), "type": "rl", "agents": agents}
    plans = json.loads((ROOT / "results/tuning" / f"plans_{scale}.json").read_text())
    return plans[strategy + ("_bus" if bus_priority else "")]


def run(case):
    strategy, bus_priority, factor, scale, seed = case
    result = simulate(scale, seed, plan_for(strategy, scale, bus_priority), factor)
    return {"strategy": strategy, "bus_priority": bus_priority, "inputs": INPUTS,
            "outside_training": outside_rl_training(strategy, scale), "guess_factor": factor, **result, "score_s": score(result, bus_priority)}


def repeat(case):
    training_run, scale, seed = case
    plan = {**plan_for("actuated", scale), "type": "rl", "agents": corridor_agents(training_run)}
    result = simulate(scale, seed, plan)
    return {"strategy": "rl_corridor", "training_run": training_run, "bus_priority": 0,
            "inputs": INPUTS,
            "outside_training": outside_rl_training("rl_corridor", scale), "guess_factor": 1.0, **result, "score_s": score(result, 0)}


def save(target, rows):
    with open(target, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[-1]))
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only", nargs="+", choices=STRATEGIES, default=STRATEGIES)
    chosen = p.parse_args().only
    target = ROOT / "results" / "runs.csv"
    kept = []
    if set(chosen) != set(STRATEGIES):
        with open(target) as f:
            kept = [r for r in csv.DictReader(f) if r["strategy"] not in chosen]
    modes = [(s, 0) for s in STRATEGIES] + [(s, 1) for s in BUS_PRIORITY]
    cases = [(*m, 1.0, d, k) for d in DEMAND_LEVELS for m in modes for k in SEEDS]
    cases += [(*m, f, d, k) for d in SENSITIVITY["levels"] for f in SENSITIVITY["factors"]
              for m in modes if m[0] in SENSITIVITY["strategies"] for k in SENSITIVITY["seeds"]]
    cases = [c for c in cases if c[0] in chosen]
    with ProcessPoolExecutor(4) as pool:
        rows = kept + list(pool.map(run, cases))
        save(target, rows)
        if "rl_corridor" in chosen:
            save(ROOT / "results" / "rl_repeats.csv", list(pool.map(
                repeat, [(r, d, k) for r in CORRIDOR_RUNS for d in DEMAND_LEVELS for k in SEEDS])))
    print(f"{len(rows)} runs written")


if __name__ == "__main__":
    main()
