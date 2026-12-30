# Tirana signal study

Can AI run traffic lights better than ordinary sensors? This project simulates three
signalised junctions on Tirana's ring road and compares fixed-time, sensor-based and
reinforcement learning (RL) signals on exactly the same traffic.

**Answer, in this model: no. The AI never clearly beat well-tuned sensors on average delay, at
any traffic level.** AI at one junction came close. AI at all three was worse, though its buses
waited less at level 1.0.

**An AI that works with the sensors instead of replacing them does better.** Its second version
clearly beats tuned sensors at five of eight traffic levels, with 3 to 6% less delay, and makes no
clear difference at level 1.0. In extreme traffic the sensors run alone. See
[version 2](docs/sensors-plus-ai-v2.md) and [version 1](docs/sensors-plus-ai.md).

**This is not a forecast for Tirana.** Nearly half of the car volume is a guess, and the
model has not been checked against real queues or travel times. The numbers show how the model
behaves, not how much time the city would save.

![Modelled corridor](network/corridor.png)

## Results in short

Average delay per vehicle, in seconds, over ten runs with different random traffic. Level 1.0
is the published morning peak where one exists, and a guess elsewhere.

| Signals | 0.4 | 0.7 | 1.0 |
| --- | --- | --- | --- |
| Fixed-time, tuned | 41 | 95 | 782 |
| Sensor-based | 41 | 90 | 620 |
| RL at one junction | 43 | 91 | 675 |
| RL at all three junctions | 50 | 134 | 819 |

All eight levels, bus delay, uncertainty and the failed pilot are in
[docs/results.md](docs/results.md).

## Documentation

| Read this | To find out |
| --- | --- |
| [How it works](docs/how-it-works.md) | The model, the signal strategies, the RL agent and how delay is measured |
| [Results](docs/results.md) | Every result, what it does and does not show |
| [Run it again](docs/reproduce.md) | Commands, what each writes, and how to add real traffic counts |
| [AI and sensors, version 2](docs/sensors-plus-ai-v2.md) | The newest AI, which adjusts the sensors instead of replacing them |
| [AI and sensors, version 1](docs/sensors-plus-ai.md) | The first AI of that kind, and how it works |
| [Decisions](docs/decisions.md) | The main choices and why, and short answers to likely questions |
| [RL redesign](docs/superpowers/specs/2026-12-25-shared-goal-rl-design.md) | The shared-goal design as fixed before its pilot |

## Quick start

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests       # about 5 minutes
```

SUMO is installed by `pip`, so nothing else is needed. The results are already in `results/`.
To produce them again, see [Run it again](docs/reproduce.md).

## Demo platform

Open `platform/index.html` in a browser. It works from the folder, without a server. It
shows how the three kinds of signal work, compares recorded simulation runs behind a divider you
can drag, and answers the main questions with moving charts. The full explanations open below
them. It also has a small game where you run the lights, with its own invented traffic, which is
not part of the study. The 3D scenes are films made in advance, so nothing heavy runs on a phone. [`films/`](films/README.md) has the model and the script that made them.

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

To replace the guesses with counts, see [Run it again](docs/reproduce.md#add-real-traffic-counts).

## Folders

| Folder | Contents |
| --- | --- |
| `data/` | Map extract, traffic volumes, bus timetable for the corridor |
| `network/` | The SUMO road network built from the map |
| `scripts/` | Everything that builds, tunes, trains, runs and reports |
| `results/` | Every run, averages, tuned plans, trained agents |
| `platform/` | The demo page |
| `films/` | The 3D model and script behind the page's films |
| `tests/` | Automatic checks of the model, the RL code and the demo data |

## Sources and licences

Syla, V. and Lala, A. (2026), Informatica 50(5), 297-310,
https://www.informatica.si/index.php/informatica/article/view/10459

Road data © OpenStreetMap contributors, ODbL. Schedule data created and provided by the
Municipality of Tirana, Directorate of Transportation and Road Traffic, CC BY-SA 4.0
(filtered to this corridor).
