# Main decisions

The choices that shape the study, why they were made, and short answers to likely questions.

## Decisions

| Decision | Why | What it costs |
| --- | --- | --- |
| Give every strategy the same vehicles for each seed | Differences then come from the signals, not from lucky traffic | - |
| Count time spent waiting outside the model as delay | Otherwise a jammed network looks better than it is | - |
| Tune fixed-time and sensor-based signals before comparing | Beating a badly set baseline proves little. An early 12% gain for RL shrank to a loss once the sensors were tuned properly and the goal changed | Hours of computing for each new input |
| Use one goal for all strategies, with side streets counted | When only average delay counted, RL cut the wait on the ring road and made G. W. Bush Street wait about 640 s | The equal weights are a choice, not a measurement |
| Keep stages, order and minimum greens the same everywhere | Only the timing differs, so the comparison stays fair | No strategy can skip or reorder stages |
| Write the sensor logic here instead of using SUMO's | SUMO's version ignores lanes that lead onto the short bridges inside a junction, and RL must switch the same stages in the same way | More code to test |
| Test eight levels, from light traffic to beyond the peak | The published volumes jam this model from about 0.7, so one level would hide the change | RL at 1.2 and 1.4 is outside its training |
| Train RL at all junctions three times and report all three | Results differ between runs with the same settings | Three times the computing. RL at one junction was still trained only once |
| Fix the last redesign and its pass mark before training | Nobody can move the goalposts after seeing results | It failed (1.68, needed 1.10 or lower), and the study stopped there |
| Publish the failure and the mistake in that design | The result is only useful if the record is complete | - |

## Likely questions

**What did you find?**
In this model, AI never clearly beat well-tuned sensors on average delay. At one junction it came
close. At all three it was worse.

**So is AI useless for traffic lights?**
The study does not show that. It tested simple, independent agents with limited training. Other
methods may do better.

**Why did the three agents do worse together?**
The likely cause is that each was rewarded only for its own junction, so a queue growing further
back cost it nothing directly. This was not proven. The redesign meant to test it failed its
pilot.

**Did AI help anyone?**
Buses, in some heavy traffic. At level 1.0 with AI at all three junctions they waited 83 s
instead of 160 s, while average delay for everyone rose by 32%.

**Can Tirana use these numbers?**
No. Four of seven entry volumes, all turning shares and the stages at two junctions are guesses or
assumptions, and the model was not checked against real queues or travel times.

**Would different traffic change the answer?**
Cutting or raising the guessed volumes by 25% never put the AI ahead. The size of the gap did
change. Turning shares and signal stages were not tested.

**Was the comparison fair?**
Mostly. All strategies had the same vehicles, stages and goal. RL saw more, because it had vehicle
counts on each lane. Sensors had a separate plan for each level, including two that RL never
trained on.

**What is new here?**
[Syla and Lala (2026)](https://www.informatica.si/index.php/informatica/article/view/10459)
already compared fixed-time and sensor-based signals on Tirana's ring road, at four junctions and
with field counts. This study adds RL, bus priority and a range of traffic levels at three
junctions, with weaker input data.

**What would you do next?**
Get real counts and confirm the stages. After that, try an AI that starts by following the
sensors.

## Reasons not written down

The project does not record why these were chosen: SUMO as the simulator, these three junctions,
and a DQN written in NumPy instead of an RL library. Add your own reasons here before presenting
the work, because people will ask.
