"""Train the `sensors_ai` network, or its control experiment `static`.

Method: proximal policy optimisation (PPO) with one network for all three junctions. In training
the AI's shifts get random noise, and shifts that did better than expected become more likely.
"Better" means fewer weighted vehicles in the whole corridor, or queued outside it, over the next
minutes. That is the shared goal: the weights are those of `simulate.score`.

Each round plays 32 runs, four per traffic level, on new seeds from 1,000,000 x run number.
Every 10 rounds the AI, without noise, plays validation seeds 201-206 at every level, and the
best checkpoint is kept. Comparison seeds (1-30) are never used here.

Usage: python scripts/train_teamwork.py --run 1 [--kind static] [--rounds 150] [--workers 4]
It saves after every round. Start the same command again to continue where it stopped.
"""
import fast  # noqa: F401  (must come first)

import argparse
import csv
import json
import os
import pickle
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

import actuated
import dqn
import make_demand
import signals
import teamwork
from common import DEMAND_LEVELS, NET, ROOT, binary
from compare import plan_for
from simulate import score, simulate

FOLDER = ROOT / "results" / "sensors_ai"
RUNS_PER_LEVEL = 4
EPISODE_END = 5400       # up to level 0.8; above it the queues also have to clear
LONG_EPISODE_END = 9000
NOISE = (0.2, 0.08)      # size of the random shifts at the start and end of training
RATE = (6e-4, 1e-4)
DISCOUNT = 0.998         # per second: looks about 8 minutes ahead
SMOOTHING = 0.98         # per 5 seconds (generalised advantage estimation)
CLIP, PASSES, BATCH = 0.2, 4, 2048
COST_SCALE = 0.02
VALIDATION_SEEDS = [201, 202, 203, 204, 205, 206]  # not the seeds the sensors were tuned on
CHECK_EVERY = 10
CARS_PER_SECOND = 6735 / 3600  # at level 1.0


class Adam:
    def __init__(self, network):
        self.network, self.steps = network, 0
        self.moments = [[[np.zeros_like(p), np.zeros_like(p)] for p in layer]
                        for layer in network.layers]

    def step(self, grads, rate):
        size = np.sqrt(sum((g ** 2).sum() for layer in grads for g in layer))
        shrink = min(1.0, 0.5 / (size + 1e-8))
        self.steps += 1
        for layer, slopes, moments in zip(self.network.layers, grads, self.moments):
            for p, grad, m in zip(layer, slopes, moments):
                grad = grad * shrink
                m[0] += 0.1 * (grad - m[0])
                m[1] += 0.001 * (grad ** 2 - m[1])
                p -= rate * (m[0] / (1 - 0.9 ** self.steps)) / (
                    np.sqrt(m[1] / (1 - 0.999 ** self.steps)) + 1e-8)


def episode(job):
    """One training run: decisions (time, inputs, shift) and the corridor every 5 seconds."""
    network, scale, seed, noise, usual = job
    plan = plan_for("actuated", scale)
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
        view, junctions = teamwork.team(plan, network, scale, noise, seed)
        recorder = teamwork.Recorder(scale, view, usual)
        last, step = junctions[0], junctions[0].step

        def step_and_record(quiet, asking=()):
            recorder.step()
            return step(quiet, asking)

        last.step = step_and_record
        actuated.run(command, plan, junctions,
                     EPISODE_END if scale < 1 else LONG_EPISODE_END)
    decisions = [x for j in junctions for x in j.record]
    times, seen, shifts = (np.array(x) for x in zip(*decisions))
    level = np.eye(len(DEMAND_LEVELS))[DEMAND_LEVELS.index(scale)]
    states = np.array([[*s, *level, i * recorder.EVERY / EPISODE_END]
                       for i, s in enumerate(recorder.states)])
    return times, seen, shifts, states, -np.array(recorder.costs) * COST_SCALE


def advantages(critic, states, rewards):
    """Per 5-second step: how much better than expected, and the target for the critic."""
    value = critic(states)[:, 0]
    keep = DISCOUNT ** teamwork.Recorder.EVERY
    extra, out = 0.0, np.zeros(len(value))
    for t in range(len(value) - 2, -1, -1):  # the last state only closes the sum
        surprise = rewards[t] + keep * value[t + 1] - value[t]
        extra = surprise + keep * SMOOTHING * extra
        out[t] = extra
    return out, out + value


def play(job):
    network, scale, seed = job
    if network is None:
        return score(simulate(scale, seed, plan_for("actuated", scale)), 0), 0.0
    result, changed = teamwork.run(scale, seed, network)
    return score(result, 0), changed


def play_all(pool, function, jobs):
    """Results in order. Heavy traffic runs first, so that no worker is left with it last."""
    futures = {pool.submit(function, jobs[i]): i
               for i in sorted(range(len(jobs)), key=lambda i: -jobs[i][1])}
    out = [None] * len(jobs)
    for f in as_completed(futures):
        out[futures[f]] = f.result()
    return out


def learn(actor, critic, adams, played, noise, rate, rng):
    seen, shifts, gain, states, targets = [], [], [], [], []
    for lot in played:
        better, target = [], []
        for times, _, _, s, r in lot:
            a, t = advantages(critic, s, r)
            better.append(a[np.minimum((times // teamwork.Recorder.EVERY).astype(int),
                                       len(a) - 1)])
            states.append(s[:-1])
            targets.append(t[:-1])
        better = np.concatenate(better)
        gain.append((better - better.mean()) / (better.std() + 1e-8))  # levels count equally
        seen.extend(x[1] for x in lot)
        shifts.extend(x[2] for x in lot)
    seen, shifts, gain = np.concatenate(seen), np.concatenate(shifts), np.concatenate(gain)
    states, targets = np.concatenate(states), np.concatenate(targets)
    before = actor(seen)
    distance = lambda mean, i: ((shifts[i] - mean) ** 2).sum(1) / (2 * noise ** 2)
    old = distance(before, slice(None))
    for _ in range(PASSES):
        for i in np.array_split(rng.permutation(len(seen)), max(1, len(seen) // BATCH)):
            mean, layers = actor.forward(seen[i])
            ratio = np.exp(np.clip(old[i] - distance(mean, i), -5, 5))
            active = np.where(gain[i] > 0, ratio < 1 + CLIP, ratio > 1 - CLIP)
            push = -(gain[i] * ratio * active)[:, None] * (shifts[i] - mean) / noise ** 2
            adams[0].step(actor.gradients(layers, push / len(i)), rate)
        for i in np.array_split(rng.permutation(len(states)), max(1, len(states) // 512)):
            value, layers = critic.forward(states[i])
            adams[1].step(critic.gradients(layers, (value - targets[i][:, None]) / len(i)), 1e-3)
    moved = float(((actor(seen) - before) ** 2).sum(1).mean() / (2 * noise ** 2))
    error = 1 - np.var(targets - critic(states)[:, 0]) / np.var(targets)
    return moved, float(error), float(np.abs(actor(seen)).mean())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--kind", choices=list(teamwork.SIZE), default="ai")
    p.add_argument("--rounds", type=int, default=150)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = f"{a.kind}_run{a.run}"
    state_file, log_file = FOLDER / f"{name}_state.pickle", FOLDER / f"{name}_training.csv"
    cases = [(x, s) for x in DEMAND_LEVELS for s in VALIDATION_SEEDS]

    with ProcessPoolExecutor(a.workers) as pool:
        base_file = FOLDER / "validation_sensors.json"
        if not base_file.exists():
            values = play_all(pool, play, [(None, *c) for c in cases])
            base_file.write_text(json.dumps({f"{x}/{s}": v[0] for (x, s), v in zip(cases, values)},
                                            indent=1) + "\n")
        base = np.array(list(json.loads(base_file.read_text()).values()))

        level_score = base.reshape(len(DEMAND_LEVELS), -1).mean(1)
        usual = {x: (v + 60) * x * CARS_PER_SECOND for x, v in zip(DEMAND_LEVELS, level_score)}

        if state_file.exists():
            actor, critic, adams, done, best, history = pickle.loads(state_file.read_bytes())
            print(f"continuing after round {done}, best {best:.4f}", flush=True)
        else:
            actor = teamwork.new_network(a.kind, a.run)
            critic = dqn.Network([teamwork.CORRIDOR + teamwork.Recorder.EXTRA + len(DEMAND_LEVELS) + 1, 64, 64, 1],
                                 np.random.default_rng([a.run, 1]))
            adams, done, best, history = (Adam(actor), Adam(critic)), 0, 1.0, []

        for k in range(done, a.rounds):
            started, rng = time.time(), np.random.default_rng([a.run, k])
            part = k / max(a.rounds - 1, 1)
            noise, rate = (x[0] + (x[1] - x[0]) * part for x in (NOISE, RATE))
            jobs = [(actor, x, 1_000_000 * a.run + 1000 * k + 10 * n + i, noise, usual[x])
                    for n, x in enumerate(DEMAND_LEVELS) for i in range(RUNS_PER_LEVEL)]
            played = play_all(pool, episode, jobs)
            lots = [played[i:i + RUNS_PER_LEVEL] for i in range(0, len(played), RUNS_PER_LEVEL)]
            moved, explained, size = learn(actor, critic, adams, lots, noise, rate, rng)
            row = {"round": k + 1, "noise": round(noise, 3), "policy_change": round(moved, 4),
                   "critic_explains": round(explained, 3), "mean_shift": round(size, 4),
                   "cost": round(float(-np.mean([x[4].sum() for x in played])), 3),
                   "validation_ratio": "", "greens_changed": "",
                   **{f"ratio_{x}": "" for x in DEMAND_LEVELS}}
            if (k + 1) % CHECK_EVERY == 0:
                out = np.array(play_all(pool, play, [(actor, *c) for c in cases]))
                by_level = (out[:, 0] / base).reshape(len(DEMAND_LEVELS), -1).mean(1)
                row["validation_ratio"] = round(float(by_level.mean()), 4)
                row["greens_changed"] = round(float(out[:, 1].mean()), 3)
                row.update({f"ratio_{x}": round(float(v), 4)
                            for x, v in zip(DEMAND_LEVELS, by_level)})
                if by_level.mean() < best:
                    best = float(by_level.mean())
                    actor.save(FOLDER / f"{name}.npz")
            history.append(row)
            with open(log_file, "w", newline="") as f:
                w = csv.DictWriter(f, list(row))
                w.writeheader()
                w.writerows(history)
            temporary = FOLDER / f"{name}_saving.pickle"
            temporary.write_bytes(pickle.dumps((actor, critic, adams, k + 1, best, history)))
            os.replace(temporary, state_file)
            print(f"{name} {k + 1}/{a.rounds} {time.time() - started:.0f}s",
                  {x: v for x, v in row.items() if v != "" and x != "round"}, flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
