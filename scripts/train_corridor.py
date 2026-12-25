"""Train three connected RL agents, one per junction, at the same time.

Each agent has its own network and reward and treats the others as part of its surroundings
("independent learners"). Traffic levels, validation and the choice of checkpoint are as in
train_rl.py. Differences from it: agents see each other's stage, half of the exploring moves
follow the actuated gap rule, and there are two learning steps per decision instead of one.

Every run is reported, because results differ between runs with the same settings.

Usage: python scripts/train_corridor.py --run 1 [--rounds 120] [--bus-priority]
"""
import argparse
import csv
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import dqn
import rl
from common import ROOT
from compare import plan_for
from signals import STAGES
from simulate import score, simulate
from train_rl import BATCH, RATE, TRAINING_LEVELS, VALIDATION, WORKERS, play

UPDATES_PER_DECISION = 2


def episode(job):
    networks, scale, seed, explore, bus_priority = job
    agents = [rl.Agent(j, network, bus_priority, explore, np.random.default_rng([seed, i]), [],
                       scale, connected=True, guided=True)
              for i, (j, network) in enumerate(networks.items())]
    return play(agents, scale, seed, bus_priority)


def evaluate(job):
    agents, scale, seed, bus_priority = job
    plan = plan_for("actuated", scale, bus_priority)
    if agents:
        plan = {**plan, "type": "rl", "agents": agents}
    return score(simulate(scale, seed, plan), bus_priority)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--rounds", type=int, default=120)
    p.add_argument("--bus-priority", action="store_true")
    a = p.parse_args()
    folder = ROOT / "results" / "rl"
    name = f"corridor{'_bus' if a.bus_priority else ''}_run{a.run}"
    first_seed = 100_000 * (a.run + (10 if a.bus_priority else 0))
    rng = np.random.default_rng(first_seed)
    learners = {j: dqn.Learner(rl.Agent.input_size(j, a.bus_priority, connected=True), 2,
                               first_seed + i, dtype=np.float32)
                for i, j in enumerate(STAGES)}
    memory = {j: [] for j in STAGES}
    latest = {j: folder / f"{name}_{j}_latest.npz" for j in STAGES}
    levels, seeds = VALIDATION["levels"], VALIDATION["seeds"]
    cases = [(x, s, a.bus_priority) for x in levels for s in seeds]
    history, best, started = [], None, time.time()
    with ProcessPoolExecutor(WORKERS) as pool:
        def validate(agents):
            jobs = [(agents, *c) for c in cases]
            return np.reshape(list(pool.map(evaluate, jobs)), (len(levels), -1)).mean(1)

        reference = validate(None)
        print("actuated score by level", reference.round(1), flush=True)
        for k in range(a.rounds):
            explore = max(0.05, 1 - k / (0.4 * a.rounds))
            networks = {j: x.online for j, x in learners.items()}
            jobs = [(networks, rng.uniform(*TRAINING_LEVELS), first_seed + k * WORKERS + i,
                     explore, a.bus_priority) for i in range(WORKERS)]
            row = {"round": k + 1, "explore": round(explore, 3)}
            played = list(pool.map(episode, jobs))
            for n, (j, learner) in enumerate(learners.items()):
                new = [p[n] for p in played]
                memory[j].extend(new)
                joined = [np.concatenate(x) for x in zip(*memory[j])]
                learner.rate = RATE[0] + (RATE[1] - RATE[0]) * k / a.rounds
                updates = UPDATES_PER_DECISION * sum(len(m[1]) for m in new)
                picks = rng.integers(0, len(joined[1]), (updates, BATCH))
                error = np.mean([learner.learn([x[i] for x in joined]) for i in picks])
                row[f"td_error_{j}"] = round(float(error), 3)
            row["validation_ratio"] = ""
            if (k + 1) % VALIDATION["every"] == 0:
                for j, learner in learners.items():
                    learner.online.save(latest[j])
                values = validate({j: str(path) for j, path in latest.items()})
                ratio = float((values / reference).mean())
                row["validation_ratio"] = round(ratio, 3)
                print(f"round {k + 1} {time.time() - started:.0f}s score by level "
                      f"{values.round(1)} ratio to actuated {ratio:.3f}", flush=True)
                if best is None or ratio < best:
                    best = ratio
                    for j, learner in learners.items():
                        learner.online.save(folder / f"{name}_{j}.npz")
            history.append(row)
            with open(folder / f"{name}_training.csv", "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)
    for path in latest.values():
        path.unlink(missing_ok=True)
    print(f"best ratio to actuated {best:.3f}")


if __name__ == "__main__":
    main()
