# First comparison (25 December 2026), kept as a record

These files are the results at commit `6c185eb`, before the tuning goal, the actuated tuning
and the RL reward were changed. To run it again, check out that commit. Do not mix these
rows with `results/runs.csv`.

What was done: every strategy was tuned for average delay over all vehicles. Actuated
control was tuned by maximum cycle and gap time only. The RL agent (`rl_one_junction`,
Elbasan Street junction) earned the same for every vehicle that left the junction.

What it showed, RL against actuated, seeds 1 to 10: average delay 6 to 7% higher at scales
0.4 to 0.6, no clear difference at 0.7, 9% lower at 0.8 and 12% lower at 1.0. Bus delay was
higher at every scale.

Why it was changed:

1. At scale 1.0, a check on two tuning seeds showed that actuated control with longer maximum
   greens, set by hand, did about as well as RL. The actuated baseline had not been tuned
   finely enough for a fair comparison.
2. In the same check, RL cut the wait on Zhan d'Ark (from about 920 s to 650 s) while the
   wait on G. W. Bush Street rose from about 95 s to 640 s. The goal said nothing about side
   streets or buses.
