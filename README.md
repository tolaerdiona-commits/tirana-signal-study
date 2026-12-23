# Tirana signal study

A SUMO simulation of three signalised junctions on Tirana's ring road, for comparing
fixed-time, sensor-based and reinforcement learning signals.

**Status: baseline only. Car volumes and signal timings are estimates, so no number here
is a finding about Tirana.**

![Modelled corridor](network/corridor.png)

## Run it

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/run_baseline.py     # about 30 s on 4 cores; writes results/
python -m pytest tests
```

`python scripts/build_network.py` rebuilds the network from the stored map extract.

## What is real and what is estimated

| Input | Source | Status |
| --- | --- | --- |
| Roads, lanes, bus lanes | OpenStreetMap, 23 December 2026 | Real data; lane links corrected by hand (`CONNECTIONS` in `build_network.py`), to confirm on site |
| Bus lines and times | Municipality GTFS, version 2026-12-21, for Wednesday 13 January 2027 | Real timetable, not observed arrivals. One line (10B towards Dollari) has an approximate entry point |
| Car volumes and turns | `data/inputs/car_demand_provisional.csv` | **Guess**, to be replaced by counts on 5 and 6 January 2027 |
| Signal stages and greens | `scripts/signals.py` | **Estimate**. The 120 s cycle and the number of stages follow Syla and Lala (2025, 2026) |
| Pedestrian stage (15 s), bus stop time (20 s) | `signals.py`, `make_demand.py` | **Estimate** |

Left out for now: motorcycles, trucks, taxis, parking, side streets, pedestrians crossing
at the junctions, and signals outside the three junctions.

## How it is measured

- Vehicles due between 07:30 and 08:30 are measured, after 15 minutes of warm-up.
- Delay is time lost inside the network **plus** time held outside it because the entry
  road is full. Without the second part, a jammed network would look better than it is.
- The simulation runs until these vehicles finish.
- Car departures, routes and speed preferences are fixed per seed, so every signal
  strategy will face the same traffic.
- "Demand 1.0" means the guessed volumes, not today's traffic.

## Data licences

Road data © OpenStreetMap contributors, ODbL. Schedule data created and provided by the
Municipality of Tirana, Directorate of Transportation and Road Traffic, CC BY-SA 4.0
(filtered to this corridor).
