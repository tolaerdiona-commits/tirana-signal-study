# AI and sensors working together, version 2

The [first version](sensors-plus-ai.md) improved on tuned sensors by about 1% at two traffic levels and
jammed in extreme traffic. This one was trained again after a flaw was found in how it learned. The rules
and all attempts are in [the design record](sensors-plus-ai-v2-design.md), written before the final test.

## In short

1. **Version 2 clearly beats tuned sensors at five of eight levels.** Average delay is 3 to 6% lower from
   0.4 to 0.8. At 1.0 there is no clear difference.
2. **Against ordinary (untuned) timers, delay is 26 to 36% lower** at levels 0.4 to 1.0. Most of that still
   comes from the sensors. No run of any strategy jammed at these levels.
3. **No extra jams in extreme traffic**, because at 1.2 and 1.4 the sensors run the lights alone. Version 1
   jammed there again, in 4 and 3 of 30 runs.
4. **Not everyone gains.** At 0.7 buses wait 3 s longer than with sensors alone. Boulevard north waits
   15 s longer at 0.7 and 35 s longer at 0.8, while the ring road from the west gains most.
5. **At 1.0 version 1 is better for buses.** It cut their delay by 13% against the sensors on this new traffic
   too. Version 2 does not.

As everywhere in this study, these are results about a partly guessed model, not about real Tirana.

## Average delay, seconds per vehicle

Seeds 1001 to 1030, used for nothing else, the same traffic for every strategy.

| Level | Ordinary timers | Tuned timers | Sensors | Version 1 | Version 2 | Version 2 minus sensors (95% interval) | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.4 | 58.4 | 41.0 | 41.3 | 41.3 | 38.7 | **-2.5 (-2.9 to -2.2)** | -6.1% |
| 0.5 | 63.6 | 45.8 | 44.3 | 44.5 | 42.7 | **-1.6 (-1.9 to -1.4)** | -3.6% |
| 0.6 | 71.1 | 57.8 | 52.1 | 51.5 | 50.4 | **-1.7 (-2.1 to -1.3)** | -3.3% |
| 0.7 | 99.2 | 84.0 | 78.3 | 77.3 | 73.5 | **-4.8 (-6.6 to -2.9)** | -6.1% |
| 0.8 | 266.9 | 206.6 | 179.6 | 176.5 | 171.1 | **-8.5 (-11.1 to -5.8)** | -4.7% |
| 1.0 | 819.2 | 751.5 | 590.2 | 591.5 | 586.6 | -3.6 (-7.7 to 0.6) | -0.6% |
| 1.2 | 1411.4 | 1317.1 | 1191.8 | 1758.6 | 1191.8 | sensors alone | |
| 1.4 | 2088.7 | 2004.3 | 1889.5 | 2260.9 | 1889.5 | sensors alone | |

Locked runs out of 30: version 1, 4 at 1.2 and 3 at 1.4. Tuned timers 1 at 1.4. Sensors 1 at 1.4, and so
version 2 as well. These averages differ from those of version 1's test, which used seeds 1 to 30.
Do not mix the two tables.

## Bus delay, seconds

| Level | Sensors | Version 1 | Version 2 | Version 2 minus sensors (95% interval) |
| --- | --- | --- | --- | --- |
| 0.4 | 35.4 | 35.4 | 35.3 | -0.1 (-1.1 to 0.8) |
| 0.5 | 38.8 | 37.6 | 36.9 | **-1.8 (-2.9 to -0.8)** |
| 0.6 | 42.0 | 40.4 | 41.1 | -0.9 (-1.8 to 0.1) |
| 0.7 | 48.3 | 47.6 | 51.4 | **3.1 (1.0 to 5.1)** |
| 0.8 | 65.4 | 63.3 | 67.6 | 2.2 (-1.1 to 5.5) |
| 1.0 | 138.9 | 121.1 | 138.0 | -1.0 (-8.8 to 6.8) |

## What changed

- **The flaw.** Version 1 took a queue to last as long as one waiting car showed up every two minutes. At 0.6
  it treated the ring road as jammed for 75 minutes, when it hardly ever had ten cars waiting.
- **The fix.** 200 simulated rush hours showed what one more vehicle on each entry road costs until the end of
  the peak. The AI then learned from 98,000 comparisons of "end this green" with "let it go on", valued that way.
- Everything else is as before: the sensors run the lights, and the AI may only end a green early or hold it
  6 s longer.

## Limits

- **One training run.** Version 1 had four, and they differed. Another run of this version could be better or worse.
- **No new control without AI.** For version 1, the same training without a view of the traffic gained
  nothing. That was not repeated here, so part of the gain could be extra tuning.
- The AI sees vehicle counts and queues on all roads, which would need cameras or similar.
- More training in the same way is unlikely to help much: the third and last round added little.
- Looking ahead in copies of the simulation before each choice was tried and made traffic worse at 0.7 and
  0.8 in a single practice run each, unless the AI knew the future.

## Files and commands

`results/sensors_ai_v2/` has the final test (`runs.csv`, `summary.csv`, `differences.csv`), the AI
(`chosen.npz`), practice results and queue costs. The code is in `scripts/lookahead.py`, `queue_cost.py`,
`train_v2.py`, `practice_v2.py` and `compare_v2.py`.

```
python -m pytest tests/test_lookahead.py
python scripts/compare_v2.py       # about 50 minutes on four cores if runs.csv is removed
```

To train again, run `queue_cost.py`, then `train_v2.py --run 1 --rounds 1` and `practice_v2.py` with its
networks, copy `chosen.npz` to `chosen_after_round1.npz`, and go on with `--rounds 2` and `--rounds 3` in the
same way. That takes about 6 hours on four cores. libsumo is needed, see [version 1](sensors-plus-ai.md).
