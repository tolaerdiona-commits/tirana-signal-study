# Tirana signal study

**Can smarter traffic lights cut the wait in Tirana?** I simulated three junctions on the city's ring
road and gave ordinary timers, road sensors and AI exactly the same traffic.

[![The website: a 3D model of the ring road next to the question "Can smarter traffic lights cut the wait in Tirana?"](docs/images/website.webp)](https://claude.ai/artifact/9nqa7pUnJ6uP9D9P7mGnmK)

**[Open the website](https://claude.ai/artifact/9nqa7pUnJ6uP9D9P7mGnmK)** to ride through rush hour, compare the signals side by side, or run
the lights yourself for a minute.

| Compare any two signals on the same traffic | Try to beat the timer and the sensors |
| --- | --- |
| ![Two halves of one junction, with an ordinary timer on the left and AI on the right](docs/images/compare.webp) | ![The game, with one button for each road](docs/images/game.webp) |

## What I found

1. **Road sensors help a lot.** They cut average delay by 21 to 33% compared with an ordinary timer, at every
   traffic level up to the assumed rush-hour peak. Part of that gain is tuning, which the timer did not get.
2. **AI on its own did not beat them.** It never clearly did better than well-tuned sensors on average delay.
3. **AI working with the sensors did, a little.** It may only end a green early or hold it slightly longer,
   and it cut delay by another 3 to 6% in light to heavy traffic. At the full peak there was no clear difference.

Average delay per vehicle in seconds, over thirty simulated rush hours with different random traffic.
100% is the assumed morning peak.

| Signals | 40% traffic | 70% traffic | 100% traffic |
| --- | --- | --- | --- |
| Ordinary timer | 58 | 99 | 819 |
| Road sensors | 41 | 78 | 590 |
| Sensors and AI together | 39 | 74 | 587 |

The AI on its own was tested separately, over ten rush hours: see [all results](docs/results.md), with
every traffic level, bus delay, uncertainty and the experiment that failed.

> **This is not a forecast for Tirana.** Nearly half of the car volume is a guess, and the model has not
> been checked against real queues or travel times. The numbers show how the model behaves, not how much
> time the city would save.

## How it is built

- **Simulation:** real streets, lanes and bus timetables, in [Eclipse SUMO](https://eclipse.dev/sumo/), driven from Python.
- **AI:** a double deep Q-network (DQN) written from scratch in NumPy, and a second AI that learned from
  98,000 comparisons of "end this green" with "let it go on".
- **Fair tests:** every signal type faces the same vehicles, on traffic that was kept out of tuning and training.
  Everything that was tuned or trained aimed at the same goal. Differences come with 95% intervals.
- **Website:** plain HTML, CSS and JavaScript with no framework. The 3D scenes are filmed in advance with
  three.js, so they stay smooth on phones.
- **Checks:** automatic tests cover the model, the AI code and the numbers on the website.

![The modelled ring road and its three junctions](network/corridor.png)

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

By Erdiona Tola, computer science student at Polis University, Tirana. The code is under the
[MIT licence](LICENSE). The data, the font and three.js keep their own
licences, listed here.

Traffic volumes: Syla, V. and Lala, A. (2026), Informatica 50(5), 297-310,
https://www.informatica.si/index.php/informatica/article/view/10459

Road data © OpenStreetMap contributors, ODbL. Schedule data created and provided by the
Municipality of Tirana, Directorate of Transportation and Road Traffic, CC BY-SA 4.0
(filtered to this corridor). The road network, the map data and the recordings built on
them contain OpenStreetMap data and stay under the ODbL. Usernames of map editors and contact details of
businesses were removed from the saved map extract. The Overpass font is under the
[SIL Open Font License](platform/fonts/OFL.txt), and three.js (`films/vendor/`) under the MIT licence.
