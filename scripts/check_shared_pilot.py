"""Check of the failed rl_shared pilot: no-override and untrained runs on the validation cases.

Usage (from the project folder): python scripts/check_shared_pilot.py
"""
import sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, "scripts")
import numpy as np
import dqn, shared
from compare import plan_for
from signals import STAGES
from simulate import score, simulate

OUT = Path(tempfile.mkdtemp())
NETS = {}
for i, j in enumerate(STAGES):   # same construction and seeds as the pilot (run 9)
    NETS[j] = str(OUT / f"{j}.npz")
    dqn.Learner(shared.input_size(j), 2, 900_000 + i, dtype=np.float32).online.save(NETS[j])

counts = {}
_decide = shared.Agent.decide
def decide(self, quiet, asking):
    action = _decide(self, quiet, asking)
    c = counts.setdefault((self.name, "move on" if self.rule else "keep"), [0, 0])
    c[0] += 1
    c[1] += action
    return action
shared.Agent.decide = decide

def case(c):
    scale, seed = c
    base = simulate(scale, seed, plan_for("actuated", scale))
    off, off_rates = shared.run(scale, seed, NETS, float("inf"))
    counts.clear()
    raw, rates = shared.run(scale, seed, NETS, 0.0)
    return (scale, seed, score(base, 0), score(off, 0), off == base, max(off_rates.values()),
            score(raw, 0), rates, dict(counts), raw["unfinished"])

if __name__ == "__main__":
    cases = [(x, s) for x in (0.5, 0.7, 1.0) for s in (101, 102, 103, 104)]
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(case, cases))
    for r in rows:
        print(r[0], r[1], "sensor", r[2], "off", r[3], "identical", r[4], "offrate", r[5],
              "untrained", r[6], "unfinished", r[9])
    ratio = lambda k: np.mean([np.mean([r[k] / r[2] for r in rows if r[0] == x]) for x in (0.5, 0.7, 1.0)])
    print("ratio overrides off", round(float(ratio(3)), 4), "untrained", round(float(ratio(6)), 3))
    for j in STAGES:
        print(j, "override share", round(float(np.mean([r[7][j] for r in rows])), 3), end="")
        for rule in ("keep", "move on"):
            n = sum(r[8].get((j, rule), [0, 0])[0] for r in rows)
            o = sum(r[8].get((j, rule), [0, 0])[1] for r in rows)
            print(f" | rule says {rule}: {o} of {n} overridden", end="")
        print()
