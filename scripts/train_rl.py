"""Train the RL agent for one junction while the other junctions run actuated control.

Training traffic uses seeds from 1000 up. After every few rounds the agent plays the validation
seeds (101 to 104); the best of these checkpoints is kept. Seeds 1-10 are never used here.
A checkpoint is judged by its `simulate.score` divided by that of actuated control on the
same vehicles, averaged over levels, so that heavy traffic does not outweigh light traffic.

Usage: python scripts/train_rl.py [--junction J3_elbasan] [--rounds 120] [--run 3]
       [--bus-priority]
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
from common import DEMAND_LEVELS, NET, RL_TRAINING_LEVELS, ROOT, binary
from compare import plan_for
from simulate import score, simulate

WORKERS = 4
TRAINING_LEVELS = RL_TRAINING_LEVELS
EPISODE_END = 4500
MEMORY = 300_000
RATE = (3e-4, 3e-5)  # learning rate at the start and end
BATCH = 128
VALIDATION = {"levels": [0.5, 0.7, 1.0], "seeds": [101, 102, 103, 104], "every": 10}


def episode(job):
    """Play one training episode with one agent and return its experience."""
    junction, network, scale, seed, explore, bus_priority = job
    agent = rl.Agent(junction, network, bus_priority, explore, np.random.default_rng(seed), [],
                     scale)
    return play([agent], scale, seed, bus_priority)[0]


def play(agents, scale, seed, bus_priority):
    """Run one training episode and return the experience of each agent."""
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
        actuated.run(command, plan_for("actuated", level, bus_priority), agents, EPISODE_END)
    out = []
    for agent in agents:
        s, a, r, g, s2 = zip(*agent.log)
        out.append((np.array(s, np.float32), np.array(a), np.array(r, np.float32),
                    np.array(g, np.float32), np.array(s2, np.float32)))
    return out


def evaluate(job):
    path, junction, scale, seed, bus_priority = job
    plan = plan_for("actuated", scale, bus_priority)
    if path:
        plan = {**plan, "type": "rl", "agents": {junction: path}}
    return score(simulate(scale, seed, plan), bus_priority)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--junction", default="J3_elbasan")
    p.add_argument("--rounds", type=int, default=120)
    p.add_argument("--run", type=int, default=3)
    p.add_argument("--bus-priority", action="store_true")
    a = p.parse_args()
    folder = ROOT / "results" / "rl"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{a.junction}_run{a.run}"
    rng = np.random.default_rng(a.run)
    learner = dqn.Learner(rl.Agent.input_size(a.junction, a.bus_priority), 2, a.run)
    memory, history, best = [], [], None
    checkpoint = folder / f"{name}_latest.npz"
    started = time.time()
    with ProcessPoolExecutor(WORKERS) as pool:
        cases = [(x, s, a.bus_priority) for x in VALIDATION["levels"] for s in VALIDATION["seeds"]]
        shape = len(VALIDATION["levels"]), -1
        reference = np.reshape(list(pool.map(evaluate, [(None, None, *c) for c in cases])), shape)
        print("actuated score by level", reference.mean(1).round(1), flush=True)
        for k in range(a.rounds):
            explore = max(0.05, 1 - k / (0.4 * a.rounds))
            jobs = [(a.junction, learner.online, rng.uniform(*TRAINING_LEVELS),
                     1000 + 10_000 * a.run + k * WORKERS + i, explore,
                     a.bus_priority) for i in range(WORKERS)]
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
                   "validation_ratio": ""}
            if (k + 1) % VALIDATION["every"] == 0:
                learner.online.save(checkpoint)
                jobs = [(str(checkpoint), a.junction, *c) for c in cases]
                values = np.reshape(list(pool.map(evaluate, jobs)), shape)
                ratio = float((values.mean(1) / reference.mean(1)).mean())
                row["validation_ratio"] = round(ratio, 3)
                print(f"round {k + 1} {time.time() - started:.0f}s score by level "
                      f"{values.mean(1).round(1)} ratio to actuated {ratio:.3f}", flush=True)
                if best is None or ratio < best:
                    best = ratio
                    learner.online.save(folder / f"{name}.npz")
            history.append(row)
            with open(folder / f"{name}_training.csv", "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)
    checkpoint.unlink(missing_ok=True)
    print(f"best ratio to actuated {best:.3f}")


if __name__ == "__main__":
    main()
