# `rl_shared` pilot: failed (2026-12-25)

One pilot of 30 rounds, judged by the rules in
`docs/superpowers/specs/2026-12-25-shared-goal-rl-design.md`. It failed, so the three training
runs were not done. This is not a result for comparison with other strategies.

Score is `score_s` divided by that of sensor-based control, on validation seeds 101-104 at
levels 0.5, 0.7 and 1.0. 1.00 is equal; lower is better.

| Stage | Score | Decisions overridden |
| --- | --- | --- |
| Untrained | 2.92 | 33% |
| 10 rounds | 13.90 | 66% |
| 20 rounds | 4.22 | 50% |
| 30 rounds | 1.68 | 33% |

Override share is the mean of the three junctions' shares. A decision happens every second
after the minimum green, so one long held green counts as many overrides.

| Pass rule | Outcome |
| --- | --- |
| At least 0.05 better than untrained | Passed (2.92 to 1.68) |
| Score 1.10 or lower | **Failed** (1.68) |
| Overrides at least 1% | Passed (33%) |

## Overrides switched off

With no overrides, all measurements were identical to sensor-based control in all 12
validation runs (score 1.00). Raw output: `overrides_off.txt`.

## Untrained agents, by what the sensor rule said

| Junction | "Keep" overridden | "Move on" overridden |
| --- | --- | --- |
| Boulevard | 260 of 36771 (0.7%) | 27167 of 30010 (91%) |
| Church bridge | 50 of 27173 (0.2%) | 421 of 3633 (12%) |
| Elbasan Street | 777 of 18956 (4%) | 29030 of 32356 (90%) |

The pilot was started twice. The first start crashed before any learning on a bug in reading
tuned plans that store a maximum cycle; it was fixed and restarted with the same seeds. The
pilot's trained networks were not kept in the project.
