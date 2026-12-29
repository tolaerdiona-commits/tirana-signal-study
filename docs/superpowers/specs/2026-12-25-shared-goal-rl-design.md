# Design: AI at three junctions with a shared goal

Status: approved 2026-12-25, committed before any training of this design.
This is the last AI redesign for the paper, whatever the result.

## Why

RL at all three junctions is worse than sensor-based (actuated) control at every traffic level.

The causes below are **likely, not proven**: the shared reward has not yet been tested.

Diagnosis at scale 0.7, seeds 101-104, agents from the training run used in `runs.csv`:

| Junctions run by AI (others sensor-based) | Average delay, s | Bajram Curri delay, s |
| --- | --- | --- |
| none | 81.8 | 128.2 |
| Boulevard only | 110.1 | 218.6 |
| Church bridge only | 105.4 | 209.2 |
| Elbasan Street only | 86.8 | 131.4 |
| all three | 124.5 | 248.7 |

- At the church bridge, the eastbound ring-road stage gets about 1,760 s of green per hour
  with AI (all three on) against 2,050 s with sensors. Stages are shorter, so there are more
  cycles and more 15 s pedestrian stages.
- Each agent is rewarded only for vehicles leaving its own junction, with quiet roads weighted
  up. A queue growing back along Bajram Curri, or waiting outside the network, costs it nothing
  directly.
- Learning is weak: the training error stays flat in all three runs, and the validation ratio
  to actuated never goes below about 1.29 and swings widely between checkpoints.

The reward being local is the most likely cause. It has not been isolated from the other
differences, and why the Boulevard agent loses is unknown.

## Goal

Find out whether AI beats sensor-based signals when the junctions share one goal. A loss or a
tie is a valid result and is reported as such.

Not goals: bus priority, a new RL library, changing the network, demand or other strategies.

## Design

New strategy `rl_shared`. `rl_corridor` and its results stay as they are.

### Shared reward

All three agents receive the same number each second: minus 0.001 times the weighted time lost
by every vehicle in the network or waiting to enter it. Time lost is
`1 - speed / allowed speed`, 1 while waiting outside, and 0 while a bus serves its stop.
Weights are those of `simulate.score` without bus priority. Discount 0.99 per second.

### Override rule

- Each second after a stage's minimum green, the sensor rule says **keep** or **move on**: move
  on if no vehicle has crossed the stage's detectors for the tuned gap time, or the stage has
  reached its tuned maximum. These are the tuned actuated plan's values for that level.
- The agent's two actions are **follow** and **override** (do the opposite). Outside training it
  overrides only if `Q(override) - Q(follow) > margin`.
- An override of "move on at the tuned maximum" extends the stage, up to 90 s of green.
- Minimum greens, stage order, yellow, all-red and the pedestrian stage cannot be overridden.
- With no overrides the signals are exactly the sensor-based ones. A test checks this.
- **Override frequency** is overrides divided by decisions, per junction, over a whole run.

### What the AI sees

The current inputs of `rl_corridor`, the sensor rule's suggestion, and the number of vehicles
waiting outside each of the seven entry roads. **The sensors used by sensor-based control do
not see these queues**, or the vehicle counts on each lane that RL already gets. A real street
would need extra equipment, so any gain may come partly from seeing more.

## Approaches considered

| Approach | Trade-off | Choice |
| --- | --- | --- |
| Shared reward only, same actions | Cleanest test of sharing, but learning is already weak and a shared reward is noisier | Not chosen |
| One agent controlling all three | Full coordination, but 8 joint actions and a much larger input for 480 runs | Not chosen |
| Shared reward, ~~starting from the sensor rule~~ choosing to follow or override it | ~~Begins near sensor-based performance~~ (wrong, see note below); a tie may only mean it copied the rule | **Proposed** |

Because two things change at once, a gain cannot be credited to either one alone.

## Training

- Three separate agents, one per junction: double DQN (`dqn.py`), two layers of 128, learning
  rate from 3e-4 to 3e-5, batch 128, one learning step per decision.
- Exploration: with probability `max(0.05, 1 - round / (0.4 * rounds))` the action is random,
  and a random action is "override" one time in ten.
- **Length: three training runs of 120 rounds, 4 simulated runs per round (480 each).**
- Traffic levels drawn evenly from 0.4 to 1.0. Training seeds: 100,000 x run number and up.

## Pilot

One run of 30 rounds (run number 9, so its own seeds). Its agents are thrown away and it is
not a result. It passes only if, on validation at margin 0:

1. the ratio to sensor-based after 30 rounds is at least 0.05 lower than the untrained agents',
2. that ratio is 1.10 or lower, and
3. the agents still override at least 1% of decisions.

If it fails, stop and report. No three training runs.

## How the final agents are chosen

Only validation seeds 101-104 at levels 0.5, 0.7 and 1.0. Seeds 1-10 are not used by this
design until all choices are fixed.

1. The measure is `score_s` divided by that of sensor-based control on the same level and seed,
   averaged over seeds, then over levels. Lower is better.
2. Every 10 rounds a checkpoint is measured at margin 0.01. Each run keeps its best one.
3. For that checkpoint, the margin is the best of 0, 0.003, 0.01, 0.03 and 0.1.
4. The headline run is the one with the best ratio. All three are reported.

## Comparison and reporting

- Against **tuned sensor-based signals without bus priority**, on seeds 1-10 at 0.4, 0.5, 0.6,
  0.7, 0.8, 1.0, 1.2 and 1.4. Levels 1.2 and 1.4 are outside the training range.
- For each level: average delay, bus delay, Bajram Curri delay, locked runs and override
  frequency, with 95% intervals of seed-paired differences for the three delays.
- A run is locked if any measured vehicle never finishes.
- "Beats sensor-based" at a level means the 95% interval of the paired difference in average
  delay is below zero for the mean of the three runs, and all three runs agree on the sign.
- All three runs are reported, whatever they show. Nothing is changed after seeds 1-10 are seen.

## Left to the builder

File layout.

---

## Note added 2026-12-25, after the pilot

The text above is as committed before training, apart from the two claims struck through.

**Outcome: the pilot failed** (score 1.68, needed 1.10 or lower). No retraining, and no three
training runs. Scores: `results/pilot_shared/`.

**Mistake in the design: the agents did not start by following the sensors.** "Follow or
override" only names the two actions. Nothing made an untrained network choose "follow": it
overrode whenever its random starting values favoured that. Untrained, it overrode "move on"
about 90% of the time at two junctions, held greens too long and scored 2.92. The claim that
this approach begins near sensor-based performance was wrong. Never overriding gives exactly
1.00. The pilot's first pass rule was therefore weak, because its starting point was so bad.

**Differences between the code and the design above**

- The code keeps only the latest 300,000 decisions per agent. The design states no limit.
- For a training level between two tuned levels, the code uses the nearest one's sensor plan.
- The code lets a green pass 90 s where the tuned sensor maximum is longer. No tuned plan
  here is.
- The test compares the measured results of a run, not the lights second by second.
- `compare_shared.py` does not name a headline run or apply the "beats sensor-based" rule. It
  was never run.
- Time lost is never counted as negative.

**Future work, not done here:** an AI that starts by following the sensors, so that training
begins at sensor-based performance and every change from it has to be learned. Whether that
would pass is unknown.
