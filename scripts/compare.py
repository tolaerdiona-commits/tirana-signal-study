"""Compare the signal strategies on the same vehicles and write results/runs.csv.

Main comparison: every strategy, demand level and seed 1-10.
Sensitivity: the volumes that are guesses are cut or raised by 25% (guess_factor), with
the signal plans left as tuned.

Usage: python scripts/compare.py
"""
import csv
import json
from concurrent.futures import ProcessPoolExecutor

from common import DEMAND_LEVELS, ROOT
from simulate import simulate

STRATEGIES = ["fixed", "fixed_tuned", "actuated"]
SEEDS = range(1, 11)
SENSITIVITY = {"factors": [0.75, 1.25], "levels": [0.5, 0.7, 1.0], "seeds": range(1, 6),
               "strategies": ["fixed_tuned", "actuated"]}
INPUTS = "provisional"  # change only when guessed volumes are replaced


def plan_for(strategy, scale):
    """Signal plan of a strategy at a demand level (None is the untuned baseline)."""
    if strategy == "fixed":
        return None
    return json.loads((ROOT / "results/tuning" / f"plans_{scale}.json").read_text())[strategy]


def run(case):
    strategy, factor, scale, seed = case
    result = simulate(scale, seed, plan_for(strategy, scale), factor)
    return {"strategy": strategy, "bus_priority": 0, "inputs": INPUTS,
            "guess_factor": factor, **result}


def main():
    cases = [(s, 1.0, d, k) for d in DEMAND_LEVELS for s in STRATEGIES for k in SEEDS]
    cases += [(s, f, d, k) for d in SENSITIVITY["levels"] for f in SENSITIVITY["factors"]
              for s in SENSITIVITY["strategies"] for k in SENSITIVITY["seeds"]]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(run, cases))
    with open(ROOT / "results" / "runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} runs written")


if __name__ == "__main__":
    main()
