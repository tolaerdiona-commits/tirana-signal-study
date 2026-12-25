"""The reinforcement learning agent for one junction.

Decision: once a stage has had its minimum green, the agent chooses every 2 seconds to keep
it or to move to the next stage. Stage order, minimum greens, yellow, all-red and pedestrian
times are the same as for the other strategies.

What it sees: vehicles and stopped vehicles on each lane near the junction, the time since each
actuated-control detector last saw a vehicle, the current stage and how long it has been
green. The vehicle numbers are more than actuated control gets; a real system would need
cameras or similar on those roads.

Reward: 1 for each vehicle that leaves the junction, discounted by 1% per second. Vehicles
leaving sooner is the same as less total delay, and vehicles stuck outside the modelled roads
need no special treatment.
"""
import numpy as np
import sumolib
import traci
import traci.constants as tc

from actuated import detector_lanes
from common import NET
from signals import ALL_RED, PEDESTRIAN, STAGES, YELLOW, min_green, program

DECIDE_EVERY = 2
LONGEST_GAP = 10  # detector gaps beyond this look the same to the agent
MAX_GREEN = 90  # every stage gets its turn, though a side road can still wait long
DISCOUNT = 0.99  # per second
REWARD_SCALE = 0.1  # keeps the learned values near 1-10
KEEP, NEXT = 0, 1

# Roads the agent sees, and the roads vehicles leave by.
SEEN = {
    "J3_elbasan": ["256333136#0", "676254470", "245454176", "256334739", "458516460",
                   "514198842", "514198843", "229347201#0", "295121388", "229347187",
                   "554135063", "295121379", "727918248#1", "458516464#1"],
}
LEAVE_BY = {"J3_elbasan": ["554135063", "295121379", "727918248#1", "458516464#1"]}


def loops(net, name):
    return [loop for stage in STAGES[name] for approach in stage["watch"]
            for loop, _, _ in detector_lanes(net, approach)]


class Agent:
    """Runs a policy. With `explore` > 0 and a `log` list it also collects experience."""

    def __init__(self, name, network, explore=0.0, rng=None, log=None):
        self.name, self.network = name, network
        self.explore, self.rng, self.log = explore, rng, log
        net = sumolib.net.readNet(str(NET), withPrograms=True)
        self.stages = STAGES[name]
        tls = next(t for t in net.getTrafficLights() if t.getID() == name)
        self.states = [s for _, s in program(tls, self.stages, [1] * len(self.stages))]
        self.lanes = [(lane.getID(), max(1.0, lane.getLength() / 7.5))
                      for e in SEEN[name] for lane in net.getEdge(e).getLanes()]
        self.loops = loops(net, name)
        self.exits = [lane.getID() for e in LEAVE_BY[name] for lane in net.getEdge(e).getLanes()]
        self.stage, self.part, self.elapsed = 0, 0, 0
        self.gone, self.pending, self.reward, self.factor = set(), None, 0.0, 1.0

    @staticmethod
    def input_size(name):
        net = sumolib.net.readNet(str(NET))
        return 2 * sum(len(net.getEdge(e).getLanes()) for e in SEEN[name]) + len(
            STAGES[name]) + 1 + len(loops(net, name))

    def start(self):
        for lane, _ in self.lanes:
            traci.lane.subscribe(lane, [tc.LAST_STEP_VEHICLE_NUMBER,
                                        tc.LAST_STEP_VEHICLE_HALTING_NUMBER])
        for lane in self.exits:
            traci.lane.subscribe(lane, [tc.LAST_STEP_VEHICLE_NUMBER,
                                        tc.LAST_STEP_VEHICLE_HALTING_NUMBER,
                                        tc.LAST_STEP_VEHICLE_ID_LIST])

    def observe(self, quiet):
        seen = traci.lane.getAllSubscriptionResults()
        values = []
        for lane, room in self.lanes:
            values.append(seen[lane][tc.LAST_STEP_VEHICLE_NUMBER] / room)
            values.append(seen[lane][tc.LAST_STEP_VEHICLE_HALTING_NUMBER] / room)
        values.extend(float(k == self.stage) for k in range(len(self.stages)))
        values.append(self.elapsed / 60)
        values.extend(min(quiet[loop], LONGEST_GAP) / LONGEST_GAP for loop in self.loops)
        return np.array(values)

    def collect(self):
        """Add this second's departures to the reward of the last decision."""
        for lane in self.exits:
            for vehicle in traci.lane.getSubscriptionResults(lane)[tc.LAST_STEP_VEHICLE_ID_LIST]:
                if vehicle not in self.gone:
                    self.gone.add(vehicle)
                    self.reward += REWARD_SCALE * self.factor
        self.factor *= DISCOUNT

    def decide(self, quiet):
        state = self.observe(quiet)
        if self.log is not None and self.pending is not None:
            self.log.append((*self.pending, self.reward, self.factor, state))
        if self.explore and self.rng.random() < self.explore:
            # mostly "keep", so that random play still produces usable greens
            action = NEXT if self.rng.random() < 0.15 else KEEP
        else:
            action = int(self.network(state[None])[0].argmax())
        self.pending, self.reward, self.factor = (state, action), 0.0, 1.0
        return action

    def finished(self, quiet):
        if self.part:
            return self.elapsed >= (YELLOW, ALL_RED)[self.part - 1]
        stage = self.stages[self.stage]
        if not stage["watch"]:
            return self.elapsed >= PEDESTRIAN
        waited = self.elapsed - min_green(stage)
        if waited < 0 or waited % DECIDE_EVERY:
            return False
        if self.elapsed >= MAX_GREEN:
            return True
        return self.decide(quiet) == NEXT

    def step(self, quiet):
        if self.log is not None:
            self.collect()
        if self.finished(quiet):
            self.elapsed = 0
            self.part = (self.part + 1) % 3
            if self.part == 0:
                self.stage = (self.stage + 1) % len(self.stages)
        self.elapsed += 1
        return self.states[3 * self.stage + self.part]
