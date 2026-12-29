# How it works

The method in plain language, with the file that holds each part. The scripts explain their
own details at the top.

## From map to result

```
OpenStreetMap extract ── build_network.py ──> road network ──┐
bus timetable (GTFS) ── extract_buses.py ──> buses, stops ───┤
traffic volumes (CSV) ───────────────────────────────────────┤
                                                             v
tune.py ──> signal plans ──> train_*.py ──> RL agents ──> compare.py ──> report.py
                                                          every run      averages
                                                             │
                                                     build_platform.py ──> demo page
```

`simulate.py` runs one simulation and measures it. Tuning, training checks and the comparison
all go through it, so they are measured the same way.

## The road model

- Three junctions: **Boulevard** (J1), **church bridge** (J2) and **Elbasan Street** (J3), with
  seven entry roads. The ring road runs on both banks of the Lana: Bajram Curri eastbound and
  Zhan d'Ark westbound.
- Roads, lanes and bus lanes come from OpenStreetMap. The links between lanes were rebuilt by
  hand from the lane tags where the automatic conversion got them wrong (`CONNECTIONS` in
  `build_network.py`). They have not been checked on site.
- The simulator is [SUMO](https://eclipse.dev/sumo/) 1.29, which moves every car and bus
  separately in one-second steps. Cars never vanish to clear a jam: SUMO's "teleporting" is off.

## The traffic

- Cars per hour come from `data/inputs/car_demand_provisional.csv`. Three entries are published
  and four are guesses. The guesses make up 3,200 of the 6,735 cars per hour at level 1.0.
- A **traffic level** multiplies all car volumes: 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2 and 1.4.
  Buses follow the timetable at every level.
- A **seed** fixes each car's departure time, route and preferred speed. The same level and seed
  give the same vehicles whatever the signals do, so strategies can be compared pair by pair.
- Seeds are kept apart: 1 to 10 for the comparison, 101 to 104 for tuning and choosing agents,
  10,000 and up for training.

The README lists [which inputs are real and which are guesses](../README.md#what-is-real-and-what-is-estimated).

## The signal strategies

| Name in the files | What it does |
| --- | --- |
| `fixed` | 120 s cycle, green shared by traffic load, no coordination. An untuned reference, **not** the city's real timings |
| `fixed_tuned` | Cycle, green shares and offsets tuned by simulation for each level |
| `actuated` | Sensor-based. A stage ends after a gap in traffic or at its maximum green. The gap and every maximum are tuned for each level |
| `rl_one_junction` | RL at Elbasan Street only. The other two run `actuated` |
| `rl_corridor` | RL at all three junctions, one agent each |

A **stage** is a set of movements that are green together. J1 has three, J2 has three (one is
for pedestrians) and J3 has four. Every strategy uses the same stages in the same order, the
same minimum greens, 3 s of yellow and 1 s of all-red. Only the timing differs.

### Sensors (`actuated.py`)

Detectors sit 40 m before most stop lines, and elsewhere where 40 m does not fit. After the
minimum green, a stage ends when no vehicle has crossed its detectors for the gap time, or when
it reaches its maximum.

### Bus priority

A bus within 80 m of its signal, with no stop left before it, asks for a green (80 m is an
assumption). Sensor-based control can hold a green up to 10 or 20 s past its maximum, or end
another stage early once it has had its minimum. Tuning decides which rules each junction uses.
RL sees the same requests. Fixed-time control has no bus priority.

### Tuning (`tune.py`)

For each level, it tries about 100 plans. The search uses two seeds, and the five best
plans are run on four seeds to pick the winner. No maximum green it chose exceeds 90 s, the RL
agent's limit.

## The RL agent

- It is a double DQN written in NumPy (`dqn.py`): a network with two hidden layers of 128 that
  estimates how good each action is.
- **Decision:** after the minimum green, every 2 seconds, keep the stage or move to the next. A
  stage ends at 90 s at the latest.
- **What it sees:** vehicles and stopped vehicles on each nearby lane, time since each detector
  last saw a vehicle, the current stage and how long it has been green.
- **Reward:** each vehicle leaving the junction earns its weight in the shared goal below, so
  vehicles from quiet roads earn more. With bus priority, buses earn more too.
- **Training:** 480 simulated runs, at levels drawn from 0.4 to 1.0. The best checkpoint is
  chosen on seeds 101 to 104.

At one junction (`train_rl.py`), run 3 is the agent without bus priority and run 4 the one with
it. Each was trained once, so the luck of training is unknown. Runs 1 and 2 belong to the
replaced first comparison.

At all three junctions (`train_corridor.py`), three agents train together. Each has its own
network and a reward for its own junction only, and sees which stage the other two are in. Half
of the exploring moves follow a simple gap rule, and there are two learning steps per decision.
This was trained three times.

### The comparison is not perfectly even

- **RL sees more.** It gets vehicle counts and queues on nearby lanes. A real junction would need
  cameras or similar for that. Sensor-based control has only its detectors.
- **Sensors are told more.** They have a plan for each traffic level, including 1.2 and 1.4. One
  RL agent handles all levels, is not told which it is in, and never trained above 1.0.

## One goal for every strategy

Tuning and training all try to make the same number small (`score` in `simulate.py`):

- without bus priority, the mean of the average delay over all vehicles and the plain average of
  the seven entry roads' delays, so quiet side streets count;
- with bus priority, average bus delay is a third equal part.

The equal parts are a choice, not a measured value.

## How delay is measured

- The simulation starts at 07:15. Vehicles due between 07:30 and 08:30 are measured, after 15
  minutes of warm-up, and traffic keeps arriving until 08:45.
- Delay is time lost inside the network **plus** time held outside it because the entry road is
  full. Without the second part, a jammed network would look better than it is.
- The run goes on until all vehicles finish, or stops 3 h 30 min after it started. A run with
  measured vehicles still waiting then is called **locked**.

## What the tests check

`tests/` has 35 tests. Among other things they check that conflicting movements never get green
together, traffic is the same for the same seed, stages respect their limits, the RL reward
matches the shared goal, and the learning code gets a simple problem right. The demo page tests check that its
numbers and main claims still match `results/`. They do **not** check
that the model matches Tirana.
