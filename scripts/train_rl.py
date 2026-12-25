"""Train the RL agent for one junction while the other junctions run actuated control.

Training traffic uses seeds from 1000 up. After every few rounds the agent plays the validation
seeds (101 to 104); the best of these checkpoints is kept. Seeds 1-10 are never used here.

Usage: python scripts/train_rl.py [--junction J3_elbasan] [--rounds 120] [--run 1]
"""
import argparse
import csv
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import actuated
import dqn
import make_demand
import rl
import signals
from common import DEMAND_LEVELS, NET, ROOT, binary
from compare import plan_for
from simulate import simulate

WORKERS = 4
EPISODE_END = 4500
MEMORY = 300_000
RATE = (3e-4, 3e-5)  # learning rate at the start and end
BATCH = 128
VALIDATION = {"levels": [0.5, 0.7, 0.8], "seeds": [101, 102, 103, 104], "every": 10}


def episode(job):
    """Play one training episode and return its experience."""
    junction, network, scale, seed, explore = job
    log = []
    agent = rl.Agent(junction, network, explore, np.random.default_rng(seed), log)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        make_demand.write(d / "vehicles.rou.xml", scale, seed)
        make_demand.write_stops(d / "stops.add.xml")
        signals.write(d / "signals.add.xml")
        actuated.write_detectors(d / "detectors.add.xml")
        command = [binary("sumo"), "-n", str(NET), "-r", str(d / "vehicles.rou.xml"), "-a",
                   ",".join(str(d / f"{n}.add.xml") for n in ("stops", "signals", "detectors")),
                   "--seed", str(seed), "--step-length", "1", "--time-to-teleport", "-1",
                   "--no-step-log", "--no-warnings", "--duration-log.disable"]
        level = min(DEMAND_LEVELS, key=lambda x: abs(x - scale))
        actuated.run(command, plan_for("actuated", level), [agent], EPISODE_END)
    s, a, r, g, s2 = zip(*log)
    return (np.array(s, np.float32), np.array(a), np.array(r, np.float32),
            np.array(g, np.float32), np.array(s2, np.float32))


def evaluate(job):
    path, junction, scale, seed = job
    plan = {**plan_for("actuated", scale), "type": "rl", "agents": {junction: path}}
    return simulate(scale, seed, plan)["all_delay_s"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--junction", default="J3_elbasan")
    p.add_argument("--rounds", type=int, default=120)
    p.add_argument("--run", type=int, default=1)
    a = p.parse_args()
    folder = ROOT / "results" / "rl"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{a.junction}_run{a.run}"
    rng = np.random.default_rng(a.run)
    learner = dqn.Learner(rl.Agent.input_size(a.junction), 2, a.run)
    memory, history, best = [], [], None
    checkpoint = folder / f"{name}_latest.npz"
    started = time.time()
    with ProcessPoolExecutor(WORKERS) as pool:
        for k in range(a.rounds):
            explore = max(0.05, 1 - k / (0.4 * a.rounds))
            jobs = [(a.junction, learner.online, rng.uniform(0.4, 0.9),
                     1000 + 10_000 * a.run + k * WORKERS + i, explore) for i in range(WORKERS)]
            new = list(pool.map(episode, jobs))
            memory.extend(new)
            while sum(len(m[1]) for m in memory) > MEMORY:
                memory.pop(0)
            joined = [np.concatenate(x) for x in zip(*memory)]
            learner.rate = RATE[0] + (RATE[1] - RATE[0]) * k / a.rounds
            updates = sum(len(m[1]) for m in new)
            error = np.mean([learner.learn([x[i] for x in joined]) for i in
                             rng.integers(0, len(joined[1]), (updates, BATCH))])
            row = {"round": k + 1, "explore": round(explore, 3), "td_error": round(error, 3),
                   "validation_delay_s": ""}
            if (k + 1) % VALIDATION["every"] == 0:
                learner.online.save(checkpoint)
                jobs = [(str(checkpoint), a.junction, x, s) for x in VALIDATION["levels"]
                        for s in VALIDATION["seeds"]]
                values = np.reshape(list(pool.map(evaluate, jobs)), (len(VALIDATION["levels"]), -1))
                score = float(values.mean())
                row["validation_delay_s"] = round(score, 1)
                print(f"round {k + 1} {time.time() - started:.0f}s delay by level "
                      f"{values.mean(1).round(1)} mean {score:.1f}", flush=True)
                if best is None or score < best:
                    best = score
                    learner.online.save(folder / f"{name}.npz")
            history.append(row)
            with open(folder / f"{name}_training.csv", "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)
    checkpoint.unlink(missing_ok=True)
    print(f"best validation delay {best:.1f}")


if __name__ == "__main__":
    main()
