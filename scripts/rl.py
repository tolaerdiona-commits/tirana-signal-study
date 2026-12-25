"""The reinforcement learning agent for one junction. The corridor has one agent per junction.

Decision: once a stage has had its minimum green, the agent chooses every 2 seconds to keep
it or to move to the next stage. Stage order, minimum greens, yellow, all-red and pedestrian
times are the same as for the other strategies.

What it sees: vehicles and stopped vehicles on each lane near the junction, the time since each
actuated-control detector last saw a vehicle, the current stage and how long it has been
green. The vehicle numbers are more than actuated control gets; a real system would need
cameras or similar on those roads.

Reward: each vehicle that leaves the junction earns its weight, discounted by 1% per second.
The weights are how much one vehicle counts in `simulate.score`, the number every strategy
is tuned for, so vehicles from quiet roads earn more. Vehicles leaving sooner is the same as
less delay, and vehicles stuck outside the modelled roads need no special treatment.

A connected agent (one of three on the corridor) also sees which stage the other junctions
are in and for how long. Each agent is rewarded only for its own junction.

With bus priority the agent also sees the buses asking for a green (the same reports that
actuated priority uses), and buses earn the extra weight they have in the score.
"""
import numpy as np
import sumolib
import traci
import traci.constants as tc

from actuated import detector_lanes
from common import DEMAND_END, ENTRIES, NET, START_CLOCK
from make_demand import car_flows, read
from signals import ALL_RED, PEDESTRIAN, STAGES, YELLOW, min_green, program

DECIDE_EVERY = 2
LONGEST_GAP = 10  # detector gaps beyond this look the same to the agent
MAX_GREEN = 90  # every stage gets its turn, though a side road can still wait long
DISCOUNT = 0.99  # per second
REWARD_SCALE = 0.1  # keeps the learned values near 1-10
KEEP, NEXT = 0, 1

# Roads the agent sees, and the roads vehicles leave by.
SEEN = {
    "J1_boulevard": ["458516557", "733048023#0", "1198776207", "458516470#1", "469955589#0",
                     "295121379", "245454181#0", "469773338", "469773340", "458516472#1",
                     "458516562#1", "37233867#1", "514142310", "554135070#0"],
    "J2_church": ["514142310", "554135070#0", "-4042272", "295121379", "245454176",
                  "676254470", "256333136#0", "-554135069", "245454181#0"],
    "J3_elbasan": ["256333136#0", "676254470", "245454176", "256334739", "458516460",
                   "514198842", "514198843", "229347201#0", "295121388", "229347187",
                   "554135063", "295121379", "727918248#1", "458516464#1"],
}
LEAVE_BY = {
    "J1_boulevard": ["458516472#1", "458516562#1", "37233867#1", "514142310"],
    "J2_church": ["245454176", "-554135069", "245454181#0"],
    "J3_elbasan": ["554135063", "295121379", "727918248#1", "458516464#1"],
}
RULE_GAP = 3  # seconds without a vehicle after which the guide moves on


def loops(net, name):
    return [loop for stage in STAGES[name] for approach in stage["watch"]
            for loop, _, _ in detector_lanes(net, approach)]


def weights(net, scale, bus_priority):
    """Weight of a car and of a bus by entry road, from the volumes at a demand level.

    An average vehicle weighs about 1 without the bus part.
    """
    cars = {way: 0.0 for way in ENTRIES.values()}
    for edges, flow in car_flows(net):
        cars[edges[0].split("#")[0]] += flow * scale
    buses = dict.fromkeys(cars, 0.0)
    for bus in read("buses.csv"):
        if 0 <= int(bus["time_s"]) - START_CLOCK < DEMAND_END:
            buses[bus["from_way"]] += 3600 / DEMAND_END
    total = sum(cars.values()) + sum(buses.values())
    parts = 3 if bus_priority else 2
    car = {way: (1 + total / len(cars) / (cars[way] + buses[way])) / parts for way in cars}
    extra = total / sum(buses.values()) / parts if bus_priority else 0
    return car, {way: w + extra for way, w in car.items()}


class Agent:
    """Runs a policy.

    With a `log` list and the `scale` of the traffic it also collects experience. `guided`
    makes half of its exploring moves follow the actuated gap rule, so that it sees sensible
    play early. A tested agent never uses the rule.
    """

    def __init__(self, name, network, bus_priority=False, explore=0.0, rng=None, log=None,
                 scale=None, connected=False, guided=False):
        self.name, self.network = name, network
        self.bus_priority, self.connected, self.guided = bus_priority, connected, guided
        self.others = []  # the other controllers, filled in by actuated.run
        self.explore, self.rng, self.log = explore, rng, log
        net = sumolib.net.readNet(str(NET), withPrograms=True)
        self.stages = STAGES[name]
        tls = next(t for t in net.getTrafficLights() if t.getID() == name)
        self.states = [s for _, s in program(tls, self.stages, [1] * len(self.stages))]
        self.lanes = [(lane.getID(), max(1.0, lane.getLength() / 7.5))
                      for e in SEEN[name] for lane in net.getEdge(e).getLanes()]
        self.loops = loops(net, name)
        self.exits = [lane.getID() for e in LEAVE_BY[name] for lane in net.getEdge(e).getLanes()]
        if log is not None:
            self.car_weight, self.bus_weight = weights(net, scale, bus_priority)
        self.stage, self.part, self.elapsed = 0, 0, 0
        self.gone, self.pending, self.reward, self.factor = set(), None, 0.0, 1.0

    @staticmethod
    def input_size(name, bus_priority, connected=False):
        net = sumolib.net.readNet(str(NET))
        return 2 * sum(len(net.getEdge(e).getLanes()) for e in SEEN[name]) + len(
            STAGES[name]) * (2 if bus_priority else 1) + 1 + len(loops(net, name)) + (
            sum(len(s) + 1 for j, s in STAGES.items() if j != name) if connected else 0)

    def start(self):
        for lane, _ in self.lanes:
            traci.lane.subscribe(lane, [tc.LAST_STEP_VEHICLE_NUMBER,
                                        tc.LAST_STEP_VEHICLE_HALTING_NUMBER])

    def watch_exits(self):
        """Called after every agent's start(), because a later subscription replaces this."""
        for lane in self.exits:
            traci.lane.subscribe(lane, [tc.LAST_STEP_VEHICLE_NUMBER,
                                        tc.LAST_STEP_VEHICLE_HALTING_NUMBER,
                                        tc.LAST_STEP_VEHICLE_ID_LIST])

    def observe(self, quiet, asking):
        seen = traci.lane.getAllSubscriptionResults()
        values = []
        for lane, room in self.lanes:
            values.append(seen[lane][tc.LAST_STEP_VEHICLE_NUMBER] / room)
            values.append(seen[lane][tc.LAST_STEP_VEHICLE_HALTING_NUMBER] / room)
        values.extend(float(k == self.stage) for k in range(len(self.stages)))
        values.append(self.elapsed / 60)
        values.extend(min(quiet[loop], LONGEST_GAP) / LONGEST_GAP for loop in self.loops)
        if self.bus_priority:
            values.extend(sum(self.states[3 * k][i] == "G" for i in asking) / 2
                          for k in range(len(self.stages)))
        if self.connected:
            for other in self.others:
                values.extend(float(k == other.stage) for k in range(len(STAGES[other.name])))
                values.append(other.elapsed / 60)
        return np.array(values)

    def collect(self):
        """Add this second's departures to the reward of the last decision."""
        for lane in self.exits:
            for vehicle in traci.lane.getSubscriptionResults(lane)[tc.LAST_STEP_VEHICLE_ID_LIST]:
                if vehicle not in self.gone:
                    self.gone.add(vehicle)
                    weight = self.bus_weight if vehicle.startswith("bus") else self.car_weight
                    entry = traci.vehicle.getRoute(vehicle)[0].split("#")[0]
                    self.reward += REWARD_SCALE * self.factor * weight[entry]
        self.factor *= DISCOUNT

    def decide(self, quiet, asking):
        state = self.observe(quiet, asking)
        if self.log is not None and self.pending is not None:
            self.log.append((*self.pending, self.reward, self.factor, state))
        if self.explore and self.rng.random() < self.explore:
            if self.guided and self.rng.random() < 0.5:
                gap = min(quiet[loop] for a in self.stages[self.stage]["watch"]
                          for loop in self.loops if loop.split("|")[0] == a)
                action = NEXT if gap >= RULE_GAP else KEEP
            else:
                # mostly "keep", so that random play still produces usable greens
                action = NEXT if self.rng.random() < 0.15 else KEEP
        else:
            action = int(self.network(state[None])[0].argmax())
        self.pending, self.reward, self.factor = (state, action), 0.0, 1.0
        return action

    def finished(self, quiet, asking):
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
        return self.decide(quiet, asking) == NEXT

    def step(self, quiet, asking=()):
        if self.log is not None:
            self.collect()
        if self.finished(quiet, asking):
            self.elapsed = 0
            self.part = (self.part + 1) % 3
            if self.part == 0:
                self.stage = (self.stage + 1) % len(self.stages)
        self.elapsed += 1
        return self.states[3 * self.stage + self.part]
