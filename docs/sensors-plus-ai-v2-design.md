# Design: AI and sensors, version 2

Started 2026-12-30, before any training or test of this version. Version 1 and its results
([write-up](sensors-plus-ai.md)) stay as they are. Notes added later are dated at the end.

## Question

Version 1 beat tuned sensors by about 1% at two of eight levels and jammed at 1.4. Can a second version
do clearly better? A tie or a loss is a valid result and will be reported.

## What was wrong with version 1

It valued a vehicle left in a queue by how long that queue would last. A queue counted as lasting as
long as one waiting car showed up every two minutes. So at level 0.6 the ring road "queued" for 75
minutes, although it hardly ever had ten cars waiting. In a check with one practice seed (301), choices
made with perfect knowledge of the next 5 minutes and this value were 13% **worse** than the sensors.
Without it they were 5% better at 0.6 and 34% worse at 0.7, where queues do last.

## What is new

1. **Queue costs are measured**, not guessed (`scripts/queue_cost.py`). With them, the same check gave 3%
   less delay at 0.7 and 10% less at 0.8 (seed 301, one run each, future known, so an upper bound and not
   a result).
2. **More lessons** for the networks, valued with those costs (`scripts/train_v2.py`).
3. **Looking ahead** (`lookahead.Planner`): where the networks see a possible gain, the AI plays both
   choices forward for 5 minutes in copies of the simulation. The copies do not know the future. Cars
   still to come, drivers' speed preferences and later turns are drawn again at random.

The rules of version 1 stay: sensors run the lights, the AI may only end a green early or hold it 6 s
longer, up to 90 s, and never touches stage order, minimum greens, yellow, all-red or the pedestrian stage.
The goal is still the shared score.

A real city would need cameras, a well-calibrated live model of its streets, and a computer that
finishes each look ahead within a second or two. Here the model is the simulator itself, which is
the best case.

## Seeds

| Use | Seeds |
| --- | --- |
| Queue costs | 50,000,000 and up |
| Lessons | 100,000,000 and up |
| Practice: choosing between options for each level | 401 to 412 |
| Final test, once, after everything is fixed | 1001 to 1030 |

Seeds 1 to 30 are not used, because version 1's results on them are known.

## Rules for the final test

- A level uses the AI only if practice beats the sensors by more than one standard error.
  Otherwise the sensors run it alone.
- Compared with ordinary timers, tuned timers, sensors, and version 1 (AI run 1), on the same traffic.
- "Better" means that the 95% interval of the seed-by-seed difference in average delay is below zero.
- Bus delay and locked runs are reported next to it.

## Notes

1. 2026-12-30: **looking ahead was dropped.** With two imagined futures per choice, on practice seed
   301, average delay was 3% worse than the sensors at 0.6, 28% worse at 0.7 and 16% worse at 0.8. At 1.0 the
   test was stopped before it finished. One choice changes little, while two possible futures differ a
   lot, so it overruled the sensors about 300 times a run, mostly by chance. The gains in "What is new", point 1, came
   mostly from knowing the future. The networks average over many thousands of lessons instead.
2. 2026-12-30, before training: **version 2 is not used above level 1.0.** Version 1 jammed at 1.4, the
   sensors themselves sometimes jam at 1.2, and jammed runs spoil the measured queue costs there (that fit
   explained nothing at 1.2). So the sensors run 1.2 and 1.4 alone.
3. 2026-12-30: practice after round 1 (49,935 lessons). The best margin beat
   the sensors by more than one standard error at all six levels: score 1 to 4% lower. A second round follows,
   on traffic played by this AI.
4. 2026-12-30: practice after round 2 (74,084 lessons): 3 to 5% lower score at
   0.4, 0.5, 0.6 and 0.8, 1 to 2% at 0.7 and 1.0. At 1.0 bolder margins sometimes jammed the model, so only the
   most careful one is of use there. A third round follows, and it is the last one, whatever it gives. Each level then
   keeps the round and margin that did best in practice, and the final test is run once.
5. 2026-12-30: practice after round 3 (98,376 lessons, all rounds in `practice.csv`). It added little and
   was worse than the earlier rounds at 0.7, 0.8 and 1.0. **Fixed for the final test** (`chosen.npz`): round 3 at 0.4, 0.5
   and 0.6, round 2 at 0.8, round 1 at 0.7 and 1.0, the sensors alone at 1.2 and 1.4. Expected from practice,
   before the usual shrinking: 5% lower score up to 0.6, 3% at 0.8, 2% at 0.7, 1% at 1.0.
   There is one training run, not several as for version 1.
