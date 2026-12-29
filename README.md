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
python scripts/tune.py       # tune the plans for each demand level (one to two hours for all levels)
python scripts/train_rl.py --run 3                  # train the RL agents (about an hour each)
python scripts/train_rl.py --run 4 --bus-priority
python scripts/train_corridor.py --run 1           # and --run 2, --run 3
python scripts/compare.py    # all runs -> results/runs.csv (about 40 min)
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

### Every strategy at every level

Averages over seeds 1 to 10, in seconds, by traffic level. **\*** marks an RL result outside the
levels its agents trained on. "Locked" counts the runs, out of 10, that did not finish; an
average that includes one is only a lower bound.

Average delay, all vehicles:

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 58 | 64 | 72 | 111 | 294 | 837 | 1471 | 2106 |
| Fixed-time, tuned | 41 | 47 | 61 | 95 | 233 | 782 | 1361 | 2058 (1 locked) |
| Sensor-based | 41 | 45 | 54 | 90 | 211 | 620 | 1232 | 1886 |
| Sensor-based, bus priority | 41 | 45 | 54 | 90 | 211 | 620 | 1232 | 1886 |
| RL, one junction | 44 | 48 | 58 | 91 | 211 | 675 | 1374* | 2132* (1 locked) |
| RL, one junction, bus priority | 47 | 52 | 67 | 110 | 268 | 793 | 1664* | 3107* (2 locked) |
| RL, all junctions | 50 | 55 | 64 | 134 | 274 | 819 | 1726* (1 locked) | 3723* (5 locked) |

Bus delay:

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 63 | 66 | 71 | 86 | 100 | 189 | 418 | 703 |
| Fixed-time, tuned | 38 | 38 | 37 | 47 | 74 | 104 | 170 | 254 (1 locked) |
| Sensor-based | 36 | 38 | 42 | 48 | 70 | 160 | 128 | 215 |
| Sensor-based, bus priority | 34 | 36 | 42 | 48 | 70 | 160 | 128 | 215 |
| RL, one junction | 36 | 39 | 43 | 53 | 67 | 134 | 154* | 222* (1 locked) |
| RL, one junction, bus priority | 39 | 39 | 45 | 52 | 61 | 117 | 113* | 653* (2 locked) |
| RL, all junctions | 42 | 46 | 52 | 68 | 75 | 83 | 96* (1 locked) | 372* (5 locked) |

Delay on Bajram Curri (the ring road entry from the west):

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 49 | 56 | 66 | 164 | 481 | 1148 | 1882 | 2594 |
| Fixed-time, tuned | 46 | 51 | 80 | 164 | 399 | 1174 | 2010 | 2784 (1 locked) |
| Sensor-based | 44 | 46 | 61 | 153 | 503 | 1177 | 2191 | 2924 |
| Sensor-based, bus priority | 44 | 46 | 61 | 153 | 503 | 1177 | 2191 | 2924 |
| RL, one junction | 44 | 46 | 62 | 146 | 499 | 1181 | 2258* | 3204* (1 locked) |
| RL, one junction, bus priority | 50 | 53 | 75 | 173 | 518 | 1235 | 2452* | 3987* (2 locked) |
| RL, all junctions | 52 | 57 | 74 | 281 | 682 | 1508 | 2666* (1 locked) | 5119* (5 locked) |

### RL at one junction

Average over seeds 1 to 10, `rl_one_junction` against `actuated`, no bus priority:

| Scale | Tuned fixed-time, s | Actuated, s | RL, s | RL minus actuated, s (95% interval) |
| --- | --- | --- | --- | --- |
| 0.4 | 41.0 | 41.3 | 43.5 | 2.1 (1.6 to 2.7) |
| 0.5 | 46.6 | 44.8 | 48.4 | 3.6 (3.1 to 4.1) |
| 0.6 | 60.9 | 53.5 | 57.7 | 4.2 (3.1 to 5.3) |
| 0.7 | 95.2 | 89.5 | 90.6 | 1.1 (-2.5 to 4.7) |
| 0.8 | 232.9 | 211.0 | 210.7 | -0.4 (-5.9 to 5.2) |
| 1.0 | 781.9 | 619.6 | 674.7 | 55.1 (37.5 to 72.7) |
| 1.2\* | 1361.0 | 1231.5 | 1374.5 | 143.0 (77.6 to 208.5) |
| 1.4\* | 2057.8 | 1886.4 | 2131.8 | 245.4 (-119.4 to 610.2) |

- **RL does not beat well-tuned actuated control here.** It is 5 to 8% worse in light traffic,
  shows no clear difference at 0.7, 0.8 and 1.4, and is 9% worse at 1.0 and 12% worse at 1.2.
- RL does beat `fixed_tuned` at 0.6, 0.8 and 1.0 (by 5, 10 and 14%), but not clearly at 1.2
  or 1.4.
- Actuated control beats `fixed_tuned` at 0.5 and above, by 4 to 21%. At 1.0 it does so by
  favouring the ring road: buses wait longer (160 s against 104 s), and so does
  G. W. Bush Street (231 s against 97 s).
- The actuated bus rules helped only slightly, at scales 0.4 and 0.5 (1 to 2 s per bus). From 0.6 up,
  tuning chose no priority at any junction, so the rows with and without it are identical.
- The RL agent with bus priority is worse on its goal than actuated control at every scale
  (at 1.4 the gap is too uncertain to call). It clearly cuts bus delay only at 0.8 and 1.0, while average delay rises by 27 and 28%.

### RL at all three junctions

| Scale | Actuated, s | RL corridor, s | Minus actuated, s (95% interval) | Three training runs, s |
| --- | --- | --- | --- | --- |
| 0.4 | 41.3 | 50.4 | 9.1 (7.9 to 10.2) | 50.4, 49.5, 51.2 |
| 0.5 | 44.8 | 54.9 | 10.2 (9.1 to 11.2) | 54.9, 53.9, 54.9 |
| 0.6 | 53.5 | 64.3 | 10.8 (9.6 to 12.0) | 64.3, 65.1, 68.0 |
| 0.7 | 89.5 | 134.3 | 44.8 (33.4 to 56.2) | 134.3, 142.4, 157.7 |
| 0.8 | 211.0 | 273.6 | 62.6 (51.6 to 73.5) | 273.6, 272.8, 278.8 |
| 1.0 | 619.6 | 819.3 | 199.6 (179.8 to 219.5) | 819.3, 761.5, 814.6 |
| 1.2\* | 1231.5 | 1726.3 | 494.8 (-35.0 to 1024.7) | 1726.3, 1604.7, 2425.0 |
| 1.4\* | 1886.4 | 3722.9 | 1836.5 (656.5 to 3016.4) | 3722.9, 5370.4, 4526.3 |

- **RL at all three junctions has higher average delay than actuated control at every level**:
  by 20 to 50% up to 1.0, 40% at 1.2 and 97% at 1.4. All three training runs agree. At 1.2 the
  95% interval includes zero, because one seed locked up. The same holds against
  `fixed_tuned` and against RL at one junction.
- Bus delay is higher at 0.4 to 0.8 and at 1.4. It is lower at 1.0 (83 s against 160 s) and,
  not clearly, at 1.2.
- Most of the loss is on Bajram Curri. At 0.7 its average delay is 281 s, against 153 s with
  actuated control. A check halfway through training showed the queue growing when the RL
  agent ran at the Boulevard or the church bridge alone, but not at Elbasan Street alone.
- This is a result about these agents: simple, independent, trained on 480 runs, with a reward
  for their own junction only. It does not show that no RL method could do better.

### Runs where traffic locked up

12 of the 740 runs in `runs.csv` did not finish: vehicles were still waiting when the
simulation ended, 3 h 30 min after it started. Whether queues were deadlocked or only too slow
has not been checked. Sensor-based control finished every run.

| Level | Guess factor | Strategy | Locked runs (seeds) |
| --- | --- | --- | --- |
| 0.7 | 1.25 | RL, all junctions | 1 (1) |
| 1.0 | 1.25 | Fixed-time, tuned | 1 (2) |
| 1.2\* | 1 | RL, all junctions | 1 (6) |
| 1.4 | 1 | Fixed-time, tuned | 1 (7) |
| 1.4\* | 1 | RL, one junction | 1 (6) |
| 1.4\* | 1 | RL, one junction, bus priority | 2 (3, 7) |
| 1.4\* | 1 | RL, all junctions | 5 (1, 2, 5, 6, 8) |

The three training runs of the corridor agents (`rl_repeats.csv`, 80 runs each) locked in 6,
10 and 10 runs, all at 1.2 or 1.4.

### A shared goal for the three junctions: failed its pilot

A second design gave all three agents one reward and let them follow or override the sensor
rule. Its 30-round pilot scored 1.68 times sensor-based control on validation (1.10 or lower
was needed to go on), so it was not trained further and has no comparison results. The design
also had a mistake: untrained agents did not start by following the sensors. See
[`results/pilot_shared/`](results/pilot_shared/README.md). This was the last AI redesign for
this study.

## Future work

- An AI that starts by following the sensors, so that training begins at sensor-based
  performance. Whether it would beat the sensors is unknown.

An earlier comparison gave RL a 12% gain at scale 1.0. That was against actuated control tuned
less finely, and for a goal that ignored side streets. It is kept, with the reasons for the
change, in [`results/first_comparison/`](results/first_comparison/README.md).

## Demo platform

Open `platform/index.html` in a browser. It works from the folder, without a server. It
explains the three kinds of signal, plays recorded simulation runs side by side, and shows
the results and their limits. The 3D scenes are films made in advance, so nothing heavy runs
on a phone. [`films/`](films/README.md) has the model and the script that made them.

After `compare.py`, run `python scripts/build_platform.py` to update the numbers and
recordings. The sentences on the page are written by hand for the current results, so run
the tests afterwards: `tests/test_platform.py` fails when the headline claims it covers no
longer match `results/`. The page leaves out rows whose `guess_factor` is not 1.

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
  one exists. 1.2 and 1.4 are above it. It is not a measured level of today's traffic.
- Fixed-time and actuated plans are tuned for each level. **The RL agents in the results
  trained on levels drawn from 0.4 to 1.0 only**, so their results at 1.2 and 1.4 are outside
  their training. `runs.csv`, `summary.csv` and `differences.csv` mark them in
  `outside_training`.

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
