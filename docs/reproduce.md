# Run it again

How to install the study, repeat it, and change its inputs. Run every command from the project
folder with the virtual environment active.

## Install

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests
```

SUMO comes with `pip`, so there is no separate install. This was checked on Linux with Python
3.13: all 44 tests passed, in about 5 minutes on four cores. Other systems have not been tried.

## See results without waiting

| To do this | Run | Writes |
| --- | --- | --- |
| Open the demo | Open `platform/index.html` in a browser | Nothing |
| Recalculate averages and differences | `python scripts/report.py` | `results/summary.csv`, `results/differences.csv` |

`report.py` takes seconds. If nothing has changed, `git status` shows no changes afterwards.

To simulate one run and compare it with the stored one:

```
cd scripts
python -c "import compare; print(compare.run(('actuated', 0, 1.0, 0.5, 1)))"
cd ..
```

The five values are strategy, bus priority, guess factor, level and seed. The output should match
that row of `results/runs.csv`.

## Repeat the whole study

**These steps overwrite the stored results, so work on a new git branch.** Run them in this order,
because each one uses the files of the one before.

| Step | Command | Writes | Time |
| --- | --- | --- | --- |
| 1. Tune the signal plans | `python scripts/tune.py` | `results/tuning/` | 1 to 2 hours |
| 2. Train RL, one junction | `python scripts/train_rl.py --run 3` | `results/rl/` | About 1 hour |
| 3. The same with bus priority | `python scripts/train_rl.py --run 4 --bus-priority` | `results/rl/` | About 1 hour |
| 4. Train RL, all junctions | `python scripts/train_corridor.py --run 1`, then `--run 2` and `--run 3` | `results/rl/` | Not recorded |
| 5. Run the comparison | `python scripts/compare.py` | `results/runs.csv`, `results/rl_repeats.csv` | 40 minutes or more |
| 6. Summarise | `python scripts/report.py` | `results/summary.csv`, `results/differences.csv` | Seconds |
| 7. Update the demo data | `python scripts/build_platform.py` | `platform/data/`, `films/data/` | Not recorded |

Times for steps 1, 2, 3 and 5 were noted when the study was made, and depend on the computer. A
sample of runs in December 2026 suggests that step 5 can take about 2 hours on four cores.

Simulations repeat exactly with the same package versions. Whether tuning and training also
repeat exactly on another computer has not been checked.

Shortcuts:

- `python scripts/tune.py --scales 0.6 1.0` tunes only those levels, and `--bus-only` only the
  bus priority rules.
- `python scripts/compare.py --only rl_one_junction` replaces only that strategy's rows.
- `python scripts/build_platform.py --no-replays` keeps the recorded traffic.

## Add real traffic counts

This is the change that would make the study say more about the real city.

1. In `data/inputs/car_demand_provisional.csv`, enter vehicles per hour for each entry road and
   the share going to each exit. Each row's shares must add up to 1.
2. Set `source` to `counted` in those rows. Only rows marked `guess` are varied in the check on
   guessed volumes.
3. In `scripts/signals.py`, correct the stages at `J1_boulevard` and `J2_church` if you have
   confirmed them.
4. When no guess is left, change `INPUTS = "provisional"` to `"counted"` in `scripts/compare.py`.
   The demo page keeps its warning until every run says `counted`. With no guesses left, the
   check on guessed volumes changes nothing, so ignore its rows.
5. Repeat the whole study from step 1. The RL agents must be trained again too, because their
   reward depends on the volumes.
6. Update the table of real and estimated inputs in the README. The demo page reads it.

Counts alone do not validate the model. That needs measured queues or travel times to compare with
the simulated ones, using the city's real signal timings.

## Rebuild the inputs

- **Road network:** `python scripts/build_network.py` rebuilds `network/corridor.net.xml` from the
  stored map extract. Only the date and folder names inside the file change.
- **Map picture:** `python scripts/plot_network.py`.
- **Buses:** `python scripts/extract_buses.py path/to/gtfs.zip` rebuilds `buses.csv` and
  `bus_stops.csv`. The timetable file used, version 2026-12-21, is not in this repository. The
  municipality's current feed is at https://pt.tirana.al/gtfs/gtfs.zip and may differ, which would
  change the results. The day used is set by `SERVICE_DATE` in the script.

## The failed pilot

`train_shared.py`, `check_shared_pilot.py` and `compare_shared.py` belong to the shared-goal
design that failed its pilot. They are not needed for the results. `compare_shared.py` was never
run, because the agents it needs were never trained.
