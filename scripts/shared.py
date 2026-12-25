"""`rl_shared`: three agents with one reward that may override the sensor rule.

Design: docs/superpowers/specs/2026-12-25-shared-goal-rl-design.md.

Each second after a stage's minimum green the sensor rule (actuated.py, with the tuned plan of
the traffic level) says keep or move on. The agent follows it or does the opposite. All agents
are rewarded for the same thing: less time lost anywhere, including outside the entry roads.
Unlike sensor-based control they see how many vehicles wait at each entry.
"""
from unittest.mock import patch

import numpy as np
import sumolib
import traci
import traci.constants as tc

import rl
import simulate
from actuated import detector_lanes
from common import ENTRIES, NET
from compare import plan_for
from signals import ALL_RED, PEDESTRIAN, STAGES, YELLOW, min_green, stage_greens
from train_rl import play

FOLLOW, OVERRIDE = 0, 1
RANDOM_OVERRIDE = 0.1       # share of exploring actions that override
REWARD_SCALE = 0.001
QUEUE_SCALE = 50            # vehicles waiting at an entry, scaled for the network input


def input_size(name):
    return rl.Agent.input_size(name, False, connected=True) + 1 + len(ENTRIES)


class Team:
    """What the three agents have in common, read once per simulated second."""

    def __init__(self):
        self.time, self.weight, self.loss = None, None, 0.0
        self.road = {}
        self.waiting = dict.fromkeys(ENTRIES.values(), 0)

    def entry(self, vehicle):
        if vehicle not in self.road:
            self.road[vehicle] = traci.vehicle.getRoute(vehicle)[0].split("#")[0]
        return self.road[vehicle]

    def update(self):
        if traci.simulation.getTime() == self.time:
            return
        self.time = traci.simulation.getTime()
        for vehicle in traci.simulation.getDepartedIDList():
            traci.vehicle.subscribe(vehicle, [tc.VAR_SPEED, tc.VAR_ALLOWED_SPEED,
                                              tc.VAR_STOPSTATE])
        pending = traci.simulation.getPendingVehicles()
        self.waiting = dict.fromkeys(ENTRIES.values(), 0)
        for vehicle in pending:
            self.waiting[self.entry(vehicle)] += 1
        if self.weight is None:
            return
        self.loss = sum(self.weight[self.entry(v)] for v in pending)
        for vehicle, values in traci.vehicle.getAllSubscriptionResults().items():
            if values and not values[tc.VAR_STOPSTATE] & 1:  # 1: standing at a stop
                lost = 1 - values[tc.VAR_SPEED] / max(values[tc.VAR_ALLOWED_SPEED], 0.1)
                self.loss += self.weight[self.entry(vehicle)] * max(0.0, lost)


class Agent(rl.Agent):
    def __init__(self, name, network, plan, team, margin=0.0, explore=0.0, rng=None, log=None,
                 scale=None):
        super().__init__(name, network, False, explore, rng, log, scale, connected=True)
        net = sumolib.net.readNet(str(NET), withPrograms=True)
        self.team, self.margin, self.rule = team, margin, False
        self.maximum, self.max_gap = stage_greens(net, plan)[name], plan["max_gap"]
        self.stage_loops = [[loop for approach in stage["watch"]
                             for loop, _, _ in detector_lanes(net, approach)]
                            for stage in self.stages]
        self.decisions, self.overrides = 0, 0
        if log is not None:
            team.weight = self.car_weight  # without bus priority a bus weighs as much as a car

    def watch_exits(self):
        """The reward does not use departures."""

    def step(self, quiet, asking=()):
        self.team.update()
        return super().step(quiet, asking)

    def collect(self):
        self.reward -= REWARD_SCALE * self.factor * self.team.loss
        self.factor *= rl.DISCOUNT

    def observe(self, quiet, asking):
        waiting = [n / QUEUE_SCALE for n in self.team.waiting.values()]
        return np.array([*super().observe(quiet, asking), float(self.rule), *waiting])

    def decide(self, quiet, asking):
        state = self.observe(quiet, asking)
        if self.log is not None and self.pending is not None:
            self.log.append((*self.pending, self.reward, self.factor, state))
        if self.explore and self.rng.random() < self.explore:
            action = int(self.rng.random() < RANDOM_OVERRIDE)
        else:
            values = self.network(state[None])[0]
            action = int(values[OVERRIDE] - values[FOLLOW] > self.margin)
        self.decisions += 1
        self.overrides += action
        self.pending, self.reward, self.factor = (state, action), 0.0, 1.0
        return action

    def finished(self, quiet, asking):
        if self.part:
            return self.elapsed >= (YELLOW, ALL_RED)[self.part - 1]
        stage = self.stages[self.stage]
        if not stage["watch"]:
            return self.elapsed >= PEDESTRIAN
        if self.elapsed < min_green(stage):
            return False
        # an override cannot pass 90 s, or the tuned maximum where that is longer
        if self.elapsed >= max(rl.MAX_GREEN, self.maximum[self.stage]):
            return True
        gap = min(quiet[loop] for loop in self.stage_loops[self.stage])
        self.rule = gap >= self.max_gap or self.elapsed >= self.maximum[self.stage]
        return self.rule != (self.decide(quiet, asking) == OVERRIDE)


def run(scale, seed, networks, margin, level=None):
    """One evaluated run: (measurements, share of decisions overridden by junction).

    `networks` maps junction to a saved network; `level` is the sensor plan's traffic level.
    """
    plan = {**plan_for("actuated", level or scale), "type": "rl", "agents": networks}
    team, agents = Team(), []

    def make(name, network, *_, **__):
        agents.append(Agent(name, network, plan, team, margin))
        return agents[-1]

    with patch.object(simulate.rl, "Agent", make):
        result = simulate.simulate(scale, seed, plan)
    return result, {a.name: round(a.overrides / max(a.decisions, 1), 4) for a in agents}


def episode(job):
    """One training episode: the experience of each agent."""
    networks, scale, seed, explore = job
    plan = plan_for("actuated", min(TRAINING_PLANS, key=lambda x: abs(x - scale)))
    team = Team()
    agents = [Agent(j, network, plan, team, 0.0, explore, np.random.default_rng([seed, i]), [],
                    scale)
              for i, (j, network) in enumerate(networks.items())]
    return play(agents, scale, seed, False)


TRAINING_PLANS = (0.4, 0.5, 0.6, 0.7, 0.8, 1.0)
assert set(STAGES) == {"J1_boulevard", "J2_church", "J3_elbasan"}
