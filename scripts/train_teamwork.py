"""Train `sensors_ai`, or its control experiment `static`, by trying both choices.

Each round:
1. Play new training traffic with the AI so far (round 1: the sensors alone). At random decision
   seconds, copy the simulation, make the opposite choice in the copy and compare
   (`teamwork.Laboratory`). This gives examples: what was seen, and what ending the green was worth.
2. Fit five small networks to all examples so far, newer rounds counting more.
3. Try several margins on validation seeds 201-206, the most careful one first. Each traffic level
   keeps the round and margin that did best there, but only if it beats the sensors by more than
   one standard error. Otherwise that level is left to the sensors.

Worth = weighted vehicle-seconds saved in the next 5 minutes, plus those saved later in queues that
last longer.

Training seeds start at 10,000,000 x run number. Comparison seeds (1-30) are never used here.
Both kinds are trained from the same examples when they have the same run number and round 1; after
that each plays its own rounds.

Usage: python scripts/train_teamwork.py --run 1 [--kind static] [--rounds 5] [--workers 4]
It saves as it goes. Start the same command again to continue where it stopped.
"""
import fast

import argparse
import csv
import json
import os
import pickle
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

import dqn
import teamwork
from common import DEMAND_LEVELS, ROOT
from compare import plan_for
from simulate import score, simulate

FOLDER = ROOT / "results" / "sensors_ai"
RUNS_PER_LEVEL = 5
END = {x: 5400 if x < 0.8 else 9000 for x in DEMAND_LEVELS}
OLDER = ROOT / "results" / "sensors_ai"
RUNS_PER_LEVEL = 5
END = {x: 5400 if x < 1 else 7200 for x in DEMAND_LEVELS}
JAM = {0.4: 60, 0.5: 60, 0.6: 100, 0.7: 300, 0.8: 600, 1.0: 1200, 1.2: 1800, 1.4: 2500}  # seconds
OLDER = 0.8                 # an example counts this much less for every round of age
MEMBERS, HIDDEN = 5, 64
MARGINS = [0.25, 0.15, 0.08, 0.03]
HOPELESS = 1.03             # a level this bad does not try a smaller margin
VALIDATION_SEEDS = [201, 202, 203, 204, 205, 206]  # not the seeds the sensors were tuned on
WORST = 3.0                 # a jammed run counts as at most three times the sensors' score


def examples(job):
    scale, seed, brain, folder = job
    saved = folder / f"{brain.kind}_{seed}.pickle"
    if not saved.exists():
        rows = teamwork.Laboratory(scale, seed, brain, END[scale]).work()
        temporary = saved.with_suffix(".part")
        temporary.write_bytes(pickle.dumps(rows))
        temporary.rename(saved)
    return pickle.loads(saved.read_bytes())


def play(job):
    scale, seed, brain = job
    if brain is None:
        return score(simulate(scale, seed, plan_for("actuated", scale)), 0), 0.0, 0.0
    result, early, held = teamwork.run(scale, seed, brain)
    return score(result, 0), early, held


def play_all(pool, function, jobs):
    """Results in order. Heavy traffic runs first, so that no worker is left with it last."""
    futures = {pool.submit(function, jobs[i]): i
               for i in sorted(range(len(jobs)), key=lambda i: -jobs[i][0])}
    out = [None] * len(jobs)
    for f in as_completed(futures):
        out[futures[f]] = f.result()
    return out


def fit_one(job):
    """One network: trained on four fifths of the runs, stopped when the rest gets worse."""
    seen, target, weight, group, seed = job
    rng = np.random.default_rng(seed)
    runs = rng.permutation(np.unique(group))
    test = np.isin(group, runs[:max(1, len(runs) // 5)])
    learner = dqn.Network([seen.shape[1], HIDDEN, HIDDEN, 1], rng)
    learner.layers[-1][0] *= 0.1
    moments = [[[np.zeros_like(p), np.zeros_like(p)] for p in layer] for layer in learner.layers]
    train = np.flatnonzero(~test)
    chance = weight[train] / weight[train].sum()
    error = lambda net: float(np.average((net(seen[test])[:, 0] - target[test]) ** 2,
                                         weights=weight[test]))
    best, kept, step = np.average(target[test] ** 2, weights=weight[test]), None, 0
    nothing = best
    for step in range(1, 6001):
        i = rng.choice(train, 512, p=chance)
        x = seen[i] + 0.02 * rng.normal(size=seen[i].shape)
        out, layers = learner.forward(x)
        grads = learner.gradients(layers, np.clip(out - target[i][:, None], -2, 2) / len(i))
        for layer, slopes, moment in zip(learner.layers, grads, moments):
            for p, g, m in zip(layer, slopes, moment):
                m[0] += 0.1 * (g - m[0])
                m[1] += 0.001 * (g ** 2 - m[1])
                p -= 5e-4 * (m[0] / (1 - 0.9 ** step) / (
                    np.sqrt(m[1] / (1 - 0.999 ** step)) + 1e-8) + 0.01 * p * (p.ndim == 2))
        if step % 100 == 0:
            now = error(learner)
            if now < best:
                best, kept, last = now, learner.copy(), step
            elif kept is not None and step - last > 1000:
                break
    return kept, 1 - best / nothing


def fit(pool, kind, rounds, seed):
    """`rounds` is a list of rounds, each a list of (scale, seed, rows)."""
    which = list(teamwork.SIZE).index(kind)
    seen, target, weight, group = [], [], [], []
    for age, lots in enumerate(reversed(rounds)):
        for scale, run_seed, rows in lots:
            if not rows:
                continue
            seen.append(np.array([r[0][which] for r in rows]))
            target.append(np.array([(r[3] + r[4], scale) for r in rows]))
            weight.append(np.full(len(rows), OLDER ** age))
            group.append(np.full(len(rows), run_seed))
    seen, target, weight, group = map(np.concatenate, (seen, target, weight, group))
    value, scale = target.T
    for x in np.unique(scale):      # every traffic level in units of its own spread
        value[scale == x] /= value[scale == x].std()
    value = np.clip(value, -3, 3)
    fitted = list(pool.map(fit_one, [(seen, value, weight, group, [seed, i])
                                     for i in range(MEMBERS)]))
    networks = [n for n, _ in fitted if n is not None]
    return networks, float(np.mean([e for _, e in fitted])), len(value)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--kind", choices=list(teamwork.SIZE), default="ai")
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--learn-from", type=int, nargs="+", default=[],
                   help="start from all the examples of these finished runs instead of round 1")
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    if not fast.FAST:
        raise SystemExit("training needs libsumo; see docs/reproduce.md")
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = f"{a.kind}_run{a.run}"
    work = ROOT / "work" / f"run{a.run}"        # not in git: large, and can be made again
    work.mkdir(parents=True, exist_ok=True)
    log_file = FOLDER / f"{name}_training.csv"
    cases = [(x, s) for x in DEMAND_LEVELS for s in VALIDATION_SEEDS]
    started = time.time()
    say = lambda *x: print(f"{name} {time.time() - started:5.0f}s", *x, flush=True)

    with ProcessPoolExecutor(a.workers) as pool:
        base_file = FOLDER / "validation_sensors.json"
        if not base_file.exists():
            values = play_all(pool, play, [(*c, None) for c in cases])
            base_file.write_text(json.dumps({f"{x}/{s}": v[0] for (x, s), v in zip(cases, values)},
                                            indent=1) + "\n")
        base = np.array(list(json.loads(base_file.read_text()).values())
                        ).reshape(len(DEMAND_LEVELS), -1)

        brain, history, rounds = teamwork.Brain(a.kind), [], []
        ratio = [1.0] * len(DEMAND_LEVELS)      # best so far for each level
        for k in range(1, a.rounds + 1):
            data = work / ("round1.pickle" if k == 1 else f"{a.kind}_round{k}.pickle")
            if k == 1 and a.learn_from and not data.exists():
                data.write_bytes(pickle.dumps([
                    lot for r in a.learn_from
                    for file in ("round1", *(f"{a.kind}_round{n}" for n in range(2, a.rounds + 1)))
                    for lot in pickle.loads((work.parent / f"run{r}" / f"{file}.pickle"
                                             ).read_bytes())]))
            if not data.exists():
                seeds = 10_000_000 * a.run + 1000 * k + 500 * (a.kind == "static" and k > 1)
                jobs = [(x, seeds + 10 * n + i, brain, work) for n, x in enumerate(DEMAND_LEVELS)
                        for i in range(RUNS_PER_LEVEL)]
                rows = play_all(pool, examples, jobs)
                data.write_bytes(pickle.dumps([(j[0], j[1], r) for j, r in zip(jobs, rows)]))
                say(f"round {k}: {sum(map(len, rows))} examples")
            rounds.append(pickle.loads(data.read_bytes()))
            done = work / f"{name}_after{k}.pickle"
            if done.exists():
                brain, ratio, history = pickle.loads(done.read_bytes())
                continue
            group, explained, count = fit(pool, a.kind, rounds, 1000 * a.run + k)
            brain.groups.append(group)
            say(f"round {k}: networks explain {explained:.3f} of unseen runs, {count} examples")
            trying = list(range(len(DEMAND_LEVELS)))
            for margin in MARGINS:
                test = teamwork.Brain(a.kind, [group], [(0, margin)] * len(DEMAND_LEVELS))
                jobs = [(DEMAND_LEVELS[n], s, test) for n in trying for s in VALIDATION_SEEDS]
                out = np.array(play_all(pool, play, jobs)).reshape(len(trying), -1, 3)
                for n, played in list(zip(trying, out)):
                    r = np.minimum(played[:, 0] / base[n], WORST)
                    mean, error = float(r.mean()), float(r.std(ddof=1) / len(r) ** 0.5)
                    if mean + error < 1 and mean < ratio[n]:
                        ratio[n], brain.plan[n] = mean, (k - 1, margin)
                    history.append({"round": k, "examples": count,
                                    "explained": round(explained, 3), "margin": margin,
                                    "level": DEMAND_LEVELS[n], "ratio": round(mean, 4),
                                    "error": round(error, 4),
                                    "ended_early": round(float(played[:, 1].mean()), 3),
                                    "held": round(float(played[:, 2].mean()), 3)})
                    if mean > HOPELESS:
                        trying.remove(n)
                say(margin, {h["level"]: h["ratio"] for h in history[-len(out):]})
                if not trying:
                    break
            say(f"round {k}: plan {brain.plan}, best ratios {np.round(ratio, 3)}, "
                f"mean {np.mean(ratio):.4f}")
            if any(brain.plan):
                brain.save(FOLDER / f"{name}.npz")
            with open(log_file, "w", newline="") as f:
                w = csv.DictWriter(f, list(history[0]))
                w.writeheader()
                w.writerows(history)
            done.write_bytes(pickle.dumps((brain, ratio, history)))
    say(f"done, validation ratio {np.mean(ratio):.4f}")


if __name__ == "__main__":
    main()
