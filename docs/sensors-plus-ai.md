# AI and sensors working together

Can an AI that watches all three junctions make well-tuned sensors better? The design, its test
rules and every failed attempt are in [the design record](sensors-plus-ai-design.md). They were
written before this test was run.

## In short

1. **Against ordinary (untuned) timers, sensors plus AI cut average delay by 21 to 31%** at levels
   0.4 to 1.0. Nearly all of that comes from the sensors. The table below shows a larger cut at 1.0,
   36.6%, because one of the 30 ordinary-timer runs jammed. Without that seed it is 26.2%.
2. **Against tuned sensors alone, the AI adds about 1%** at 0.6 and 0.8. At 0.5, 0.7, 1.0 and 1.2
   there is no clear difference. At 0.4 it leaves the lights to the sensors.
3. **At 1.0, buses wait 24 s less than with sensors alone** (125 s against 149 s), with no clear
   change in average delay. This was one of several measures, not the main one.
4. **At 1.4 the AI is worse.** Traffic locked up in 8 of its 30 runs, and in none with sensors.

As everywhere in this study, these are results about a partly guessed model, not about real Tirana.

## How it works

The sensors run the lights. Every second after a green's minimum, small neural networks predict
what ending that green now would do to the whole corridor in the next minutes. If they are sure
enough that the sensors are wrong, the AI ends the green early or holds it 6 s longer. Otherwise
the sensors decide. It overrules them rarely: at most about one green in ten at the levels tested.

It learned by trying both choices. The simulation was copied at a random moment, the copy did the
opposite, and the results were compared. That gave about 35,000 examples per training run.

The AI sees vehicle counts and queues on all roads, which sensors do not. A real street would need
cameras or similar.

## Average delay, seconds per vehicle

Seeds 1 to 30, the same traffic for every strategy. The headline AI is training run 1, picked by
its score on separate validation seeds.

| Level | Ordinary timers | Tuned timers | Sensors | Sensors + AI | AI minus sensors (95% interval) |
| --- | --- | --- | --- | --- | --- |
| 0.4 | 58.0 | 41.0 | 41.3 | 41.3 | 0 (left to the sensors) |
| 0.5 | 63.6 | 46.3 | 44.8 | 44.8 | 0.0 (-0.4 to 0.3) |
| 0.6 | 71.3 | 58.9 | 52.8 | 52.2 | **-0.6 (-1.1 to -0.1)** |
| 0.7 | 105.7 | 90.0 | 82.8 | 83.2 | 0.4 (-0.9 to 1.6) |
| 0.8 | 279.0 | 217.4 | 195.4 | 193.0 | **-2.4 (-4.3 to -0.6)** |
| 1.0 | 961.1 | 767.4 | 606.8 | 609.2 | 2.4 (-1.5 to 6.4) |
| 1.2 | 1607.5 | 1424.7 | 1556.5 | 1242.7 | -313.8 (-818.6 to 191.0) |
| 1.4 | 2123.3 | 2035.8 | 1899.3 | 2947.7 | **1048.5 (320.4 to 1776.5)** |

Locked runs out of 30: ordinary timers 1 at 1.0 and 1 at 1.2. Tuned timers 1 at 1.2 and 1 at 1.4.
Sensors 2 at 1.2. Sensors + AI 1 at 1.2 and 8 at 1.4. A locked run makes an average far larger, which is why
1.2 looks like a big gain but is not a clear one.

The ordinary-timer run that locked at 1.0 is seed 11: 4,937 s average delay and 3,513 vehicles
unfinished. It is the only ordinary-timer run that locked at levels 0.4 to 1.0. Leaving seed 11 out for both
strategies, the averages at 1.0 are 824.0 s for ordinary timers and 608.1 s for sensors + AI. The table keeps every run.

## All four training runs, and the control

Average delay minus sensors alone, in seconds. Bold: the 95% interval leaves out zero.

| Level | AI run 1 (headline) | AI run 2 | AI run 3 | AI run 4 | Sensors re-tuned, no AI |
| --- | --- | --- | --- | --- | --- |
| 0.4 | 0 | 0 | **-0.6** | **-0.4** | 0 |
| 0.5 | 0.0 | -0.3 | 0.0 | 0.1 | 0 |
| 0.6 | **-0.6** | **-0.7** | -0.3 | **-0.5** | 0 |
| 0.7 | 0.4 | 0.7 | -0.8 | -1.2 | -0.2 |
| 0.8 | **-2.4** | **-11.2** | **-4.2** | -0.7 | **2.3** |
| 1.0 | 2.4 | 0 | -2.7 | -1.0 | 0 |
| 1.2 | -313.8 | -204.5 | 0 | 0 | 0 |
| 1.4 | **1048.5** | **892.3** | 155.2 | 282.5 | 0 |

- "0" without decimals: that strategy leaves the level to the sensors.
- **The gain at 0.8 is the most consistent one**: three of four runs clearly gain, from 1.2 to 5.7%.
  Run 2 is not the headline, because picking it now would be choosing the winner after the race.
- **The control gained nowhere.** It had the same training but could not see traffic. So at 0.8 the
  gain comes from watching the traffic, not from extra tuning.
- Run 4 learned from the examples of runs 1 to 3 as well. More examples did not clearly help.

## Why the practice numbers looked better

On validation seeds the runs seemed 1 to 4% better at most levels. Those seeds were also used to
pick the best round and margin for each level, which flatters the result. The table above uses traffic
that played no part in training or choosing. Seeds 1 to 10 had been used by the earlier comparison
of the older strategies, seeds 11 to 30 by nothing.

Two lessons for a next version: more validation seeds, and no AI control at 1.4, where a single
lucky seed (the sensors jammed on it) decided the choice.

## Also learned: sensors can jam too

The [earlier results](results.md) say that sensor-based control finished every run. That holds for their
seeds 1 to 10. With 30 seeds it locked twice at 1.2.

## Files and commands

`results/sensors_ai/` has `runs.csv`, `summary.csv`, `differences.csv`, the trained networks and all
training logs. The code is in `scripts/teamwork.py`, `train_teamwork.py` and
`compare_teamwork.py`.

```
python -m pytest tests/test_teamwork.py
python scripts/compare_teamwork.py       # an hour or more on four cores if runs.csv is removed
```

Training needs `pip install libsumo==1.29.0` on Linux. On the training machine libsumo did not load at
first, because it looked for a `libFOX` file under another name. A link with that name to the copy in
`sumo_data/.libs`, in a folder on `LD_LIBRARY_PATH`, fixed it. Each AI run took about 1.7 hours on
four cores. A graphics card does not help: nearly all the time goes to the traffic simulation, which runs on the processor.
