# Tirana signal study

A SUMO simulation of three signalised junctions on Tirana's ring road, for comparing
fixed-time, sensor-based and reinforcement learning signals.

**Status: fixed-time, tuned fixed-time and sensor-based control work. RL and bus priority
come next. Several inputs are guesses and the model is not validated, so the numbers show
how the model behaves, not how much time Tirana would save.**

![Modelled corridor](network/corridor.png)

## Run it

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests
python scripts/tune.py       # tune the plans for each demand level (slow)
python scripts/compare.py    # all runs -> results/runs.csv
python scripts/report.py     # averages and paired differences
```

`python scripts/build_network.py` rebuilds the network from the stored map extract.

## Strategies

| Name | What it does |
| --- | --- |
| `fixed` | 120 s cycle, green shared by traffic load, no coordination. An untuned reference, **not** the city's real timings |
| `fixed_tuned` | Cycle, green shares and offsets tuned by simulation for each demand level |
| `actuated` | Detectors 40 m before the stop line. A stage ends after a gap in traffic or at its maximum. Maximum cycle and gap time are tuned the same way |

All use the same stages, minimum greens, 3 s yellow and 1 s all-red. Tuning uses seeds 101
and 102; the comparison uses seeds 1 to 10.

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

To add real counts, edit `car_demand_provisional.csv` (set `source` to `counted`) and run the
last three commands again.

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
measurements. `guess_factor` is 1 in the main comparison; 0.75 and 1.25 are the sensitivity
check, which changes only the guessed volumes. `summary.csv` and `differences.csv` are
averages and seed-paired differences with 95% intervals. `results/tuning/` holds every plan
tried and the plan chosen.

## Sources and licences

Syla, V. and Lala, A. (2026), Informatica 50(5), 297-310,
https://www.informatica.si/index.php/informatica/article/view/10459

Road data © OpenStreetMap contributors, ODbL. Schedule data created and provided by the
Municipality of Tirana, Directorate of Transportation and Road Traffic, CC BY-SA 4.0
(filtered to this corridor).
