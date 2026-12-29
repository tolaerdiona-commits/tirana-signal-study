# Design: AI and sensors working together (`sensors_ai`)

Written and committed on 2026-12-29, before any training of this design. Notes added later are
dated at the end.

## Question

Can an AI that watches all three junctions make well-tuned sensors better, by adjusting them
while they run? A tie or a loss is a valid result and will be reported.

## Design

- **The sensors run the lights** with their tuned plan for each traffic level. A green ends after
  a gap in traffic or at its maximum.
- **The AI adjusts two settings**, the gap and the maximum green, once per second for the running
  stage. Stage order, minimum greens, yellow, all-red and the pedestrian stage are out of its
  reach. No maximum passes 90 s, and gaps stay between 1 and 10 s.
- **It sees the whole corridor**: vehicles on the roads a green empties and fills, on the
  competing roads, queues outside the model, and what the other two junctions are doing (the
  exact list is `INPUTS` in `teamwork.py`). This is more than the sensors see. A real street would need
  cameras or similar.
- **It starts as the sensors.** All weights start at zero, which changes nothing. The failed
  `rl_shared` pilot lacked this. A test checks that results are identical.
- **One shared goal**: `simulate.score` of the whole corridor, the goal the sensors were tuned for.
- **Method:** reinforcement learning by evolution strategies (direct policy search) on a linear
  policy of 180 weights. It scores whole runs, so it needs no per-second reward, which was the
  suspected weakness of the earlier agents.

## Control experiment

A gain could come from more tuning rather than from an AI reacting to traffic. So `static` gets
the same trainer, budget and two settings, but one fixed shift per traffic level and no view of
the traffic (144 numbers). **Only a gain over `static` as well can be credited to the AI's live
view.**

## Training and choosing

- 16 pairs of runs a round, all eight levels equally. Seeds from 1,000,000 x run number.
- A 30-round pilot (run 9) comes first and is thrown away. Settings may be changed after it, using
  validation seeds only, and every attempt is recorded below.
- Then three AI runs and one `static` run of the same length. Each keeps its checkpoint with
  the best validation ratio (score divided by the sensors' score, seeds 101-104, mean of levels).
- The headline run is the one with the best validation ratio. All are reported.

## Comparison

- Seeds 1-30, once, after everything above is fixed. Seeds 11-30 have never been used by any part of
  the study. Seeds 1-10 were used by the earlier comparison, but not for training or choosing.
- Against `fixed`, `fixed_tuned`, `actuated` and `static`, at all eight levels.
- "Better" at a level means that the 95% interval of the seed-paired difference in average delay is
  below zero for the headline run. Whether the other two runs agree is reported next to it.
- Average delay, bus delay, delay by entry road and locked runs are reported.

## Attempts

1. 2026-12-29, pilot stopped after 2 of 30 rounds, before any validation. Random changes of size
   0.15 often jammed the model (mean training ratio 1.25) and jammed runs took minutes. Changed:
   random changes 0.08, step 0.02 (was 0.04), and a training run now ends as jammed after 400 s
   without an arrival. Validation and comparison runs are never cut short.
2. 2026-12-29, evolution strategies with those settings, stopped after 11 of 30 rounds. Validation
   at round 10 was 1.042 (4% worse than the sensors) and the weights moved without direction. In a
   check of 16 random changes, none clearly beat the sensors and most were worse. So the tuned
   sensors sit near a local best, and scoring only whole runs gives too weak a signal.
   Log: `results/sensors_ai/failed_pilots/`.
3. 2026-12-29, **method changed to PPO**, before any comparison run. It replaces "Method",
   "policy of 180 weights", "144 numbers", "16 pairs of runs a round" and "once per second" above:
   - One neural network (two layers of 64) serves all three junctions. Its last layer starts at zero, so it
     still starts exactly as the sensors.
   - It decides when a green passes its minimum and every 5 s after that. It sees more detail (all
     14 road stretches, all outside queues, all stages, the detectors' gaps).
   - It learns from every decision: more weighted vehicles arriving anywhere in the corridor in
     the next minutes is good. The weights are those of the shared score.
   - `static` uses the same trainer and budget but sees only stage and traffic level.
   - 32 runs a round, four per level.
   Everything under "Training and choosing" and "Comparison" stays, apart from the pairs.
4. 2026-12-29, PPO as in 3, stopped after 11 of 40 rounds: validation 1.145 at round 10. It had
   learned to shorten nearly all greens, which pays at once and costs later. On eight fresh seeds at
   0.7 that alone made the score 13% worse. The gap changes were harmless. Log:
   `results/sensors_ai/failed_pilots/`. Changed:
   - The cost is now the weighted number of vehicles present or queued each second, and the
     trainer looks further ahead (discount 0.998 per second, smoothing 0.98).
   - Smaller random shifts (0.2 falling to 0.08, was 0.3 to 0.12), because large ones teach the AI to
     counter its own noise.
   - Training runs at 1.0 and above last until 9,000 s, so the AI also learns how queues clear.
   - **Validation seeds are now 201-206, not 101-104.** The sensors were tuned on 101-104, and score
     2 to 5% better there than on fresh seeds at 0.6 to 0.8. That made the check too strict.
5. 2026-12-29, PPO with the queue-based cost, stopped after 22 of 40 rounds: validation 1.060 at round
   20, level with the sensors up to 1.0 (0.99 to 1.03) but with a jam at 1.4. Log in
   `failed_pilots/`. One finding on the way: the tuned sensors also jam sometimes (seed 202 at 1.4).
6. 2026-12-29, **method changed again, before any comparison run**: learn from trying both choices.
   This replaces the PPO method in 3 and 4.
   - At random decision seconds the simulation is copied. The copy makes the opposite choice, and
     the difference over the next 5 minutes is measured. Networks learn to predict it.
   - The AI now overrules single decisions: end this green now, or hold it 6 s more, up to 90 s.
     It does so only when the predicted gain passes a margin. Without a clear prediction the sensors decide, so it
     still starts exactly as the sensors.
   - `static` learns from the same kind of examples, but sees only stage, level, seconds of green
     and the sensor rule.
   - Validation tries four margins (0.05 to 0.3) and keeps the best network and margin.
   First try, round 1: 0.975 at 0.4 and 0.977 at 0.5, but 1.4 to 3.0 from 0.7 up. The AI favoured side
   streets, and a ring road queue that lasts for the rest of the peak was counted for 5 minutes only.
7. 2026-12-29: as 6, but vehicles lost from a lasting queue count for as long as that queue lasts.
   Round 1 with margin 0.2: 0.97 to 1.01 up to 0.8, 1.05 at 1.0 and 1.41 at 1.4. Smaller margins were
   worse. Stopped after round 1.
8. 2026-12-29: as 7, with two safeguards. The networks' answer is moved towards zero by how much they
   disagree. Each traffic level gets its own margin, as the sensors have their own plan for each, and
   a level where validation is not better than the sensors by more than one standard error is left to the sensors.
   Validation, round 1, best margin per level: 0.99 at 0.4, 0.97 at 0.5 and 0.8, 0.98 to 0.99 at
   0.6 and 0.7, and the levels from 1.0 up left to the sensors. Round 2 was better up to 0.6 (0.96 at 0.5) but
   worse at 0.7 and above. Log: `results/sensors_ai/failed_pilots/try_both_choices.log`.
9. 2026-12-29, **the final design, used for runs 1 to 3 and `static`**, three rounds each. As 8, and:
   - Each level keeps the round and margin that did best on validation.
   - A queue counts as over only when its entry has been free for 120 s. Before, one second without
     a waiting car ended it, so the cost of a queue that comes and goes was missed.
   - Careful margins are tried first, and a level that does worse than 1.03 skips the bolder ones.
   `static` learns from the same round 1 as AI run 1, then plays its own rounds.
10. 2026-12-29, **added before any comparison run**, after AI run 1 and during `static`: AI run 4. The
    networks explained more of unseen runs as examples were added (0.05, 0.09, 0.12). So run 4 starts
    from all the examples of runs 1 to 3 together, then plays its own rounds 2 and 3
    (`--learn-from 1 2 3`). It can become the headline run by the same rule. It is not independent of
    the other three.
