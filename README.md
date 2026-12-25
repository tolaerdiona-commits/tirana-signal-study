# Tirana signal study

A SUMO simulation of three signalised junctions on Tirana's ring road, for comparing
fixed-time, sensor-based and reinforcement learning signals.

**Status: fixed-time, tuned fixed-time and sensor-based control work, RL at one
junction works with and without bus priority, and RL at all three junctions without it. Several inputs are guesses and the model is not validated, so the numbers show
how the model behaves, not how much time Tirana would save.**

![Modelled corridor](network/corridor.png)

## Run it

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests
python scripts/tune.py       # tune the plans for each demand level (about 75 min)
python scripts/train_rl.py --run 3                  # train the RL agents (about an hour each)
python scripts/train_rl.py --run 4 --bus-priority
python scripts/train_corridor.py --run 1           # and --run 2, --run 3
python scripts/compare.py    # all runs -> results/runs.csv (about 30 min)
python scripts/report.py     # averages and paired differences
```

`python scripts/build_network.py` rebuilds the network from the stored map extract.

## Strategies

| Name | What it does |
| --- | --- |
| `fixed` | 120 s cycle, green shared by traffic load, no coordination. An untuned reference, **not** the city's real timings |
| `fixed_tuned` | Cycle, green shares and offsets tuned by simulation for each demand level |
| `actuated` | Detectors 40 m before the stop line. A stage ends after a gap in traffic or at its maximum. The maximum green of every stage and the gap time are tuned for each demand level |
| `rl_one_junction` | RL at the Elbasan Street junction only (`J3_elbasan`); the other two run `actuated` |
| `rl_corridor` | RL at all three junctions, one agent each |

All use the same stages, minimum greens, 3 s yellow and 1 s all-red. Tuning uses seeds 101
to 104; the comparison uses seeds 1 to 10.

### One goal for every strategy

Fixed-time, actuated and RL are all tuned to make the same number small, `simulate.score`:

- without bus priority, the mean of (average delay over all vehicles) and (the plain average
  of the seven entry roads' average delays), so quiet side streets count;
- with bus priority, average bus delay is a third equal part.

The equal parts are a choice, not a measured value. Every part is reported separately too.

### Bus priority

A bus within 80 m of its signal, with no stop left before it, asks for a green (80 m is an
assumption). Actuated control can hold a green up to 10 or 20 s past its maximum, or end
another stage early once it has had its minimum. Which rules each junction uses is tuned.
RL sees the same requests. Fixed-time control has no bus priority.

### The RL agent

- A double DQN in plain NumPy (`dqn.py`). After the minimum green it decides every 2 seconds
  to keep the stage or move to the next one, up to 90 s of green.
- Each vehicle leaving the junction earns its weight in the goal above, so vehicles from quiet
  roads, and buses with bus priority, earn more.
- It sees vehicle and queue numbers on the roads around the junction. Actuated control does
  not have these. On the other hand, actuated control has a plan for each demand level, while
  one agent handles all levels without being told which one it is in.
- It trains on seeds from 10,000 up. The best checkpoint is chosen on seeds 101 to 104.
- Run 3 is the agent without bus priority and run 4 the agent with it. Runs 1 and 2 belong to
  the first comparison. Each version was trained once, so the intervals cover traffic seeds,
  not the luck of training.

For `rl_corridor` (`train_corridor.py`) three agents train together, each with its own network
and a reward for its own junction only. Each also sees which stage the other two junctions are
in. Half of the exploring moves follow the actuated gap rule, and there are two learning steps
per decision. It was trained three times, 480 simulated runs each. `runs.csv` holds training
run 1, which was best on validation; `results/rl_repeats.csv` holds all three.

## What the results show so far

Average over seeds 1 to 10, `rl_one_junction` against `actuated`, no bus priority:

| Scale | Tuned fixed-time, s | Actuated, s | RL, s | RL minus actuated, s (95% interval) |
| --- | --- | --- | --- | --- |
| 0.4 | 41.0 | 41.3 | 43.5 | 2.1 (1.6 to 2.7) |
| 0.5 | 46.6 | 44.8 | 48.4 | 3.6 (3.1 to 4.1) |
| 0.6 | 60.9 | 53.5 | 57.7 | 4.2 (3.1 to 5.3) |
| 0.7 | 95.2 | 89.5 | 90.6 | 1.1 (-2.5 to 4.7) |
| 0.8 | 232.9 | 211.0 | 210.7 | -0.4 (-5.9 to 5.2) |
| 1.0 | 781.9 | 619.6 | 674.7 | 55.1 (37.5 to 72.7) |

- **RL does not beat well-tuned actuated control here.** It is 5 to 8% worse in light traffic,
  shows no clear difference at 0.7 and 0.8, and is 9% worse at 1.0.
- RL does beat `fixed_tuned` at 0.6, 0.8 and 1.0 (by 5, 10 and 14%).
- Actuated control beats `fixed_tuned` at 0.5 and above, by 4 to 21%. At 1.0 it does so by
  favouring the ring road: buses wait longer (160 s against 104 s), and so does
  G. W. Bush Street (231 s against 97 s).
- The actuated bus rules helped only slightly, at scales 0.4 and 0.5 (1 to 2 s per bus). From 0.6 up,
  tuning chose no priority at any junction, so the rows with and without it are identical.
- The RL agent with bus priority is worse on its goal than actuated control at every scale.
  It cuts bus delay only at 0.8 and 1.0, while average delay rises by 27 and 28%.

### RL at all three junctions

| Scale | Actuated, s | RL corridor, s | Minus actuated, s (95% interval) | Three training runs, s |
| --- | --- | --- | --- | --- |
| 0.4 | 41.3 | 50.4 | 9.1 (7.9 to 10.2) | 50.4, 49.5, 51.2 |
| 0.5 | 44.8 | 54.9 | 10.2 (9.1 to 11.2) | 54.9, 53.9, 54.9 |
| 0.6 | 53.5 | 64.3 | 10.8 (9.6 to 12.0) | 64.3, 65.1, 68.0 |
| 0.7 | 89.5 | 134.3 | 44.8 (33.4 to 56.2) | 134.3, 142.4, 157.7 |
| 0.8 | 211.0 | 273.6 | 62.6 (51.6 to 73.5) | 273.6, 272.8, 278.8 |
| 1.0 | 619.6 | 819.3 | 199.6 (179.8 to 219.5) | 819.3, 761.5, 814.6 |

- **RL at all three junctions is worse than actuated control at every level**, by 20 to 50% on
  average delay. It is also worse than `fixed_tuned` at every level, and worse than RL at one
  junction. All three training runs agree, so this is not one unlucky run.
- Bus delay is higher at 0.4 to 0.7 and lower only at 1.0 (83 s against 160 s).
- Most of the loss is on Bajram Curri. At 0.7 its average delay is 281 s, against 153 s with
  actuated control. A check halfway through training showed the queue growing when the RL
  agent ran at the Boulevard or the church bridge alone, but not at Elbasan Street alone.
- This is a result about these agents: simple, independent, trained on 480 runs, with a reward
  for their own junction only. It does not show that no RL method could do better.

### Runs where traffic locked up

In 2 of the 600 runs queues blocked the junctions and traffic never cleared: `fixed_tuned`
(guess factor 1.25, scale 1.0) and `rl_corridor` (guess factor 1.25, scale 0.7). Their delay is
only a lower bound, so do not quote averages for those two cases. `locked_runs` marks them.

An earlier comparison gave RL a 12% gain at scale 1.0. That was against actuated control tuned
less finely, and for a goal that ignored side streets. It is kept, with the reasons for the
change, in [`results/first_comparison/`](results/first_comparison/README.md).

## Demo platform

Open `platform/index.html` in a browser. It works from the folder, without a server. It
replays recorded simulation runs on a map, compares the strategies, and saves charts as
PNG or SVG. A strategy with no runs is shown as "no results yet".

After `compare.py`, run `python scripts/build_platform.py` to update it. To preview a
results file without rebuilding, use "Open a results file" on the page. The page leaves out
rows whose `guess_factor` is not 1, and keeps its "not findings" warning until every run
says `counted`.

## What is real and what is estimated

| Input | Source | Status |
| --- | --- | --- |
| Roads, lanes, bus lanes | OpenStreetMap, 23 December 2026 | Real data; lane links rebuilt by hand from the lane tags (`CONNECTIONS` in `build_network.py`), not checked on site |
| Bus lines and times | Municipality GTFS, version 2026-12-21, for Wednesday 13 January 2027 | Real timetable, not observed arrivals. One line (10B towards Dollari) has an approximate entry point |
| Volumes on Zhan d'Ark, Elbasan Street and G. W. Bush Street | Syla and Lala (2026), Figure 3: average of 07:00-08:00 and 08:00-09:00 | **Published**, read from a screenshot. The Zhan d'Ark road name is partly hidden and the second-hour figures are cut at the edge |
| Volumes on the other four entries, all turning shares | `data/inputs/car_demand_provisional.csv` | **Guess** |
| J3 stages | Syla and Lala (2026), Figure 5 | Published |
| J1 and J2 stages | `scripts/signals.py` | **Assumption**; only the number of stages is published |
| Pedestrian stage (15 s), bus stop time (20 s) | `signals.py`, `make_demand.py` | **Estimate** |

Left out for now: motorcycles, trucks, taxis, parking, side streets, pedestrians crossing
at J1 and J3, and signals outside the three junctions.

To add real counts, edit `car_demand_provisional.csv` (set `source` to `counted`) and run
the steps from `tune.py` onwards again.

## How it is measured

- Vehicles due between 07:30 and 08:30 are measured, after 15 minutes of warm-up.
- Delay is time lost inside the network **plus** time held outside it because the entry
  road is full. Without the second part, a jammed network would look better than it is.
- The simulation runs until these vehicles finish.
- Car departures, routes and speed preferences are fixed per seed, so every strategy
  faces the same traffic.
- `scale` is the share of the volumes in the demand file: 1.0 is the published peak where
  one exists. It is not a measured level of today's traffic.

## Results files

`results/runs.csv` has one row per run: `strategy`, `bus_priority` (0 or 1), `inputs`
(`provisional`, `published` or `counted`), `guess_factor`, `scale`, `seed`, then the
measurements, the average delay by entry road (`delay_<road>_s`) and `score_s`, the tuning
goal. `score_s` is defined differently with and without bus priority, so compare it only
within one of them. `guess_factor` is 1 in the main comparison; 0.75 and 1.25 are the sensitivity
check, which changes only the guessed volumes. `summary.csv` and `differences.csv` are
averages and seed-paired differences with 95% intervals. `results/tuning/` holds every plan
tried and the plan chosen. `results/rl/` holds the trained agents and the training curves.

## Sources and licences

Syla, V. and Lala, A. (2026), Informatica 50(5), 297-310,
https://www.informatica.si/index.php/informatica/article/view/10459

Road data © OpenStreetMap contributors, ODbL. Schedule data created and provided by the
Municipality of Tirana, Directorate of Transportation and Road Traffic, CC BY-SA 4.0
(filtered to this corridor).
