# Results

What the simulations showed, and how far to trust it. Read
[How it works](how-it-works.md) first if the names of the signal strategies are new.

## In short

1. **The AI never clearly beat well-tuned sensors on average delay, at any traffic level.**
2. RL at one junction was 5 to 12% worse at 0.4, 0.5, 0.6, 1.0 and 1.2, with no clear
   difference at 0.7, 0.8 and 1.4.
3. RL at all three junctions was worse at every level, by 20 to 50% up to 1.0. At 1.2 the
   difference is uncertain.
4. The AI helped buses in some heavy traffic, and other vehicles paid for it.
5. Sensors beat tuned fixed-time signals at 0.5 and above, by 4 to 21%.
6. A redesigned AI with a shared goal failed its pilot and was not trained further.

**These are results about a model.** Its volumes are partly guessed and it has not been
validated, so none of them is a claim about real Tirana.

## How to read the tables

- **Level** is the share of the traffic volumes in the input file. 1.0 is the published peak
  where one exists. It is not a measured level of today's traffic.
- Delay is in seconds per vehicle, averaged over traffic seeds 1 to 10.
- **95% interval:** each strategy met the same traffic for each seed, so differences are taken
  seed by seed. If the interval includes zero, there is **no clear difference**. It covers
  random traffic only, not wrong inputs or the luck of training. With 11 strategy pairs, many
  levels and many measures, some narrow "clear" differences are expected by chance.
- **\*** marks an RL result above 1.0, outside the levels its agents trained on.
- **Locked** counts the runs, out of 10, that did not finish. An average that includes one is
  only a lower bound.

## Every strategy at every level

Average delay, all vehicles:

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 58 | 64 | 72 | 111 | 294 | 837 | 1471 | 2106 |
| Fixed-time, tuned | 41 | 47 | 61 | 95 | 233 | 782 | 1361 | 2058 (1 locked) |
| Sensor-based | 41 | 45 | 54 | 90 | 211 | 620 | 1231 | 1886 |
| Sensor-based, bus priority | 41 | 45 | 54 | 90 | 211 | 620 | 1231 | 1886 |
| RL, one junction | 43 | 48 | 58 | 91 | 211 | 675 | 1374* | 2132* (1 locked) |
| RL, one junction, bus priority | 47 | 52 | 67 | 110 | 268 | 793 | 1664* | 3107* (2 locked) |
| RL, all junctions | 50 | 55 | 64 | 134 | 274 | 819 | 1726* (1 locked) | 3723* (5 locked) |

Bus delay:

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 63 | 66 | 71 | 86 | 100 | 189 | 417 | 703 |
| Fixed-time, tuned | 38 | 38 | 37 | 47 | 74 | 104 | 171 | 254 (1 locked) |
| Sensor-based | 35 | 38 | 42 | 48 | 70 | 160 | 128 | 215 |
| Sensor-based, bus priority | 34 | 36 | 42 | 48 | 70 | 160 | 128 | 215 |
| RL, one junction | 36 | 39 | 43 | 53 | 67 | 134 | 153* | 222* (1 locked) |
| RL, one junction, bus priority | 39 | 39 | 45 | 52 | 61 | 117 | 113* | 653* (2 locked) |
| RL, all junctions | 42 | 46 | 52 | 67 | 75 | 83 | 96* (1 locked) | 372* (5 locked) |

Delay on Bajram Curri (the ring road entry from the west):

| Strategy | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 1.0 | 1.2 | 1.4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-time, untuned | 49 | 56 | 66 | 164 | 481 | 1148 | 1882 | 2594 |
| Fixed-time, tuned | 46 | 51 | 80 | 164 | 399 | 1174 | 2010 | 2784 (1 locked) |
| Sensor-based | 45 | 46 | 61 | 153 | 503 | 1177 | 2191 | 2924 |
| Sensor-based, bus priority | 45 | 46 | 61 | 153 | 503 | 1177 | 2191 | 2924 |
| RL, one junction | 45 | 46 | 62 | 146 | 499 | 1181 | 2258* | 3204* (1 locked) |
| RL, one junction, bus priority | 50 | 53 | 75 | 173 | 518 | 1235 | 2452* | 3987* (2 locked) |
| RL, all junctions | 52 | 57 | 74 | 281 | 682 | 1508 | 2667* (1 locked) | 5119* (5 locked) |

From about 0.7 the model becomes congested, and at 1.0 the average delay is ten minutes or
more under every strategy. Results there compare ways of managing a jam.

## Sensors against fixed-time

- Sensors beat tuned fixed-time at 0.5 and above, by 4 to 21%. At 0.5 the gain is borderline;
  at 0.4 there is no clear difference.
- At 1.0 nearly all of the gain is on one ring road entry, Zhan d'Ark (486 s against 992 s).
  Bajram Curri does not gain (1177 s against 1174 s). Others pay: buses wait 160 s against
  104 s, G. W. Bush Street 231 s against 97 s, and Elbasan Street 282 s against 137 s.
- **Bus priority rules hardly mattered.** Tuning chose them only at 0.4 and 0.5, at the
  Boulevard. Buses gained 1.4 s at 0.4, and at 0.5 the gain of 2.1 s is not clear. From 0.6 up
  tuning chose no priority at any junction, so both rows are identical.

## RL at one junction

RL runs the Elbasan Street junction and sensors run the other two. No bus priority:

| Level | Tuned fixed-time, s | Sensor-based, s | RL, s | RL minus sensor-based, s (95% interval) |
| --- | --- | --- | --- | --- |
| 0.4 | 41.0 | 41.3 | 43.5 | 2.1 (1.6 to 2.7) |
| 0.5 | 46.6 | 44.8 | 48.4 | 3.6 (3.1 to 4.1) |
| 0.6 | 60.9 | 53.5 | 57.7 | 4.2 (3.1 to 5.3) |
| 0.7 | 95.2 | 89.5 | 90.6 | 1.1 (-2.5 to 4.7) |
| 0.8 | 232.9 | 211.0 | 210.7 | -0.4 (-5.9 to 5.2) |
| 1.0 | 781.9 | 619.6 | 674.7 | 55.1 (37.5 to 72.7) |
| 1.2\* | 1361.0 | 1231.5 | 1374.5 | 143.0 (77.6 to 208.5) |
| 1.4\* | 2057.8 | 1886.4 | 2131.8 | 245.4 (-119.4 to 610.2) |

- RL is 5 to 8% worse in light traffic, 9% worse at 1.0 and 12% worse at 1.2.
- RL does beat tuned fixed-time at 0.6, 0.8 and 1.0 (by 5, 10 and 14%), but not clearly at 0.7,
  1.2 or 1.4. It is worse at 0.4, and at 0.5 there is no clear difference.
- **With bus priority**, RL is worse on its own goal than sensors at every level, though at 1.4
  the gap is too uncertain to call. It clearly cuts bus delay only at 0.8 (by 9.5 s) and 1.0
  (by 43 s), while average delay rises by 27 and 28%.

## RL at all three junctions

Trained three times. The main table uses training run 1, which was best on validation.

| Level | Sensor-based, s | RL, s | RL minus sensor-based, s (95% interval) | Three training runs, s |
| --- | --- | --- | --- | --- |
| 0.4 | 41.3 | 50.4 | 9.1 (7.9 to 10.2) | 50.4, 49.5, 51.2 |
| 0.5 | 44.8 | 54.9 | 10.2 (9.1 to 11.2) | 54.9, 53.9, 54.9 |
| 0.6 | 53.5 | 64.3 | 10.8 (9.6 to 12.0) | 64.3, 65.1, 68.0 |
| 0.7 | 89.5 | 134.3 | 44.8 (33.4 to 56.2) | 134.3, 142.4, 157.7 |
| 0.8 | 211.0 | 273.6 | 62.6 (51.6 to 73.5) | 273.6, 272.8, 278.8 |
| 1.0 | 619.6 | 819.3 | 199.6 (179.8 to 219.5) | 819.3, 761.5, 814.6 |
| 1.2\* | 1231.5 | 1726.3 | 494.8 (-35.0 to 1024.7) | 1726.3, 1604.7, 2425.0 |
| 1.4\* | 1886.4 | 3722.9 | 1836.5 (656.5 to 3016.4) | 3722.9, 5370.4, 4526.3 |

- **Average delay is higher than with sensors at every level**, and all three training runs
  agree. At 1.2 the interval includes zero, because one seed locked up.
- It is also higher than with tuned fixed-time signals and with RL at one junction, again not
  clearly at 1.2.
- **Buses:** clearly slower at 0.4 to 0.7 and clearly faster at 1.0 (83 s against 160 s). At
  0.8, 1.2 and 1.4 there is no clear difference.
- **Where the time is lost** changes with traffic. At 0.7 and 0.8 it is mostly Bajram Curri (at
  0.7, 281 s against 153 s). From 1.0 up, Zhan d'Ark loses more in total (at 1.0, 855 s against
  486 s). These shares weight each road by its input volume.
- **Which agents lose it:** at 0.7 on the four validation seeds, sensors alone gave 82 s. RL at
  the Boulevard alone gave 110 s, at the church bridge alone 105 s, and at Elbasan Street alone
  87 s. The [redesign](superpowers/specs/2026-12-25-shared-goal-rl-design.md) has these figures
  and the likely, unproven, causes.
- This is about these agents: simple, independent, trained on 480 runs each time, with a reward
  for their own junction only. It does not show that no RL method could do better.

## If the guessed volumes are wrong

The four guessed entry volumes were cut and raised by 25%, with five seeds and unchanged signal
plans. RL minus sensor-based average delay, in seconds (95% interval):

| Level | Strategy | Guesses cut 25% | Main result | Guesses raised 25% |
| --- | --- | --- | --- | --- |
| 0.5 | RL, one junction | 5.1 (3.0 to 7.1) | 3.6 (3.1 to 4.1) | 2.7 (0.5 to 4.9) |
| 0.7 | RL, one junction | 6.1 (3.4 to 8.8) | 1.1 (-2.5 to 4.7) | 2.8 (-4.8 to 10.5) |
| 1.0 | RL, one junction | 100.3 (43.6 to 157.0) | 55.1 (37.5 to 72.7) | 50.5 (11.9 to 89.0) |
| 0.5 | RL, all junctions | 9.8 (8.1 to 11.5) | 10.2 (9.1 to 11.2) | 18.1 (10.4 to 25.8) |
| 0.7 | RL, all junctions | 12.4 (10.1 to 14.6) | 44.8 (33.4 to 56.2) | 969.4 (-1418.2 to 3357.0), 1 locked |
| 1.0 | RL, all junctions | 162.4 (122.4 to 202.4) | 199.6 (179.8 to 219.5) | 242.0 (195.7 to 288.4) |

RL never comes out ahead, so the main finding does not hang on these volumes being exactly
right. The size of the gap does. Turning shares, signal stages, bus stop times and driver
behaviour were not varied.

## Runs where traffic locked up

12 of the 740 runs in `runs.csv` did not finish: vehicles were still waiting when the
simulation ended, 3 h 30 min after it started. Whether queues were deadlocked or only too slow
has not been checked. Sensor-based control finished every run
(on seeds 1 to 10; with 30 seeds it [locked twice at 1.2](sensors-plus-ai.md)).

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

## A shared goal for the three junctions: failed its pilot

A second design gave all three agents one reward and let them follow or override the sensor
rule. Its 30-round pilot scored 1.68 times sensor-based control on validation (lower is better),
and 1.10 or lower was needed to go on. It was not trained further and has no comparison results.

The design also had a mistake: untrained agents did not start by following the sensors. The
record is in [`results/pilot_shared/`](../results/pilot_shared/README.md). This was the last AI
redesign for this study.

## An earlier result that no longer stands

A first comparison gave RL a 12% gain at 1.0. That was against sensors tuned less finely, and
for a goal that ignored side streets. **Do not quote it.** It is kept, with the reasons for the
change, in [`results/first_comparison/`](../results/first_comparison/README.md).

## Future work

- Real counts for the guessed roads and turning shares, and confirmed stages at the Boulevard
  and the church bridge. Without these no result can be applied to the real city.
- An AI that starts by following the sensors, so that training begins at sensor-based
  performance. Whether it would beat the sensors is unknown.

## How these figures were checked

On 29 December 2026:

- All three strategy tables, the RL tables, the intervals and the locked runs were recomputed
  from, or compared with, `runs.csv`, `rl_repeats.csv` and `differences.csv`.
- `report.py` was run again and gave the same `summary.csv` and `differences.csv`.
- 12 of the 740 runs were simulated again, covering every strategy. All measurements were
  identical to the stored ones.

Not repeated: tuning, training and the other 728 runs.

## Result files

| File in `results/` | Contents |
| --- | --- |
| `runs.csv` | One row per run: the settings, delays, queues, delay by entry road and `score_s` |
| `summary.csv` | Averages with 95% intervals |
| `differences.csv` | Seed-by-seed differences between strategies, with 95% intervals |
| `rl_repeats.csv` | All three training runs of RL at all junctions |
| `tuning/` | Every signal plan tried and the plan chosen, by level |
| `rl/` | Trained agents and training curves |
| `pilot_shared/`, `first_comparison/` | The failed pilot and the replaced first comparison |

Columns that need explaining:

- `strategy` uses the short names in [How it works](how-it-works.md#the-signal-strategies), and
  `bus_priority` is 0 or 1.
- `scale` is the traffic level.
- `guess_factor` is 1 in the main comparison. 0.75 and 1.25 are the check on guessed volumes.
- `inputs` is `provisional`, `published` or `counted`. Every run so far is `provisional`.
- `outside_training` is 1 for RL above level 1.0.
- `unfinished` counts measured vehicles that never arrived. More than 0 means a locked run.
- `score_s` is the tuning goal. It is defined differently with and without bus priority, so
  compare it only within one of them.
