"""Sensor-based (vehicle-actuated) control.

Each stage stays green for a minimum time. After that it ends as soon as no vehicle has
crossed its detectors for `max_gap` seconds, or when it reaches its maximum green. Stages
always run in the same order, with the same yellow, all-red and pedestrian times as the
fixed-time plan.

Written here instead of using SUMO's own actuated logic, because SUMO ignores lanes that
lead onto the short bridges inside a junction, and because the RL agent will switch the
same stages in the same way.

Bus priority (plan["bus"], set per junction) uses standard rules. A bus near the signal, with no stop left
before it, asks for its green. If it has green, the stage may run up to `extend` seconds past
its maximum. If not and `early` is set, the running stage ends at its minimum green.
Stage order, minimum greens and the pedestrian stage never change.
"""
import os

import sumolib
import traci
import traci.constants as tc

from common import NET, SIM_END
from signals import ALL_RED, PEDESTRIAN, STAGES, YELLOW, min_green, program, stage_greens

BUS_RANGE = 80  # metres before the signal where a bus is noticed: ASSUMPTION
SETBACK = 40  # metres from stop line to detector, as in Syla and Lala (2026)

# Where the setback does not fit: approach -> (road, lanes or None for all, metres from its end)
ELSEWHERE = {
    "256333136#0": ("245454176", None, 5),
    "256334739": ("458516460", None, 18),
    "469432609#0>554135063": ("229347187", [2], 15),   # left-turn lane on the bridge
    "295121389#0>295121379": ("295121388", [2], 15),
    "469773338>458516472#1": ("469773338", [3], 15),
    "469773340>469779164#2": ("469773340", [2], 15),
}


def detector_lanes(net, approach):
    road, wanted, setback = ELSEWHERE.get(approach, (approach, None, SETBACK))
    return [(f"{approach}|{lane.getIndex()}", lane.getID(), max(1, lane.getLength() - setback))
            for lane in net.getEdge(road).getLanes()
            if wanted is None or lane.getIndex() in wanted]


def write_detectors(target):
    net = sumolib.net.readNet(str(NET))
    with open(target, "w") as f:
        f.write("<additional>\n")
        for stages in STAGES.values():
            for approach in (a for stage in stages for a in stage["watch"]):
                for name, lane, pos in detector_lanes(net, approach):
                    f.write(f'  <inductionLoop id="{name}" lane="{lane}" pos="{pos:.1f}" '
                            f'period="100000" file="NUL"/>\n')
        f.write("</additional>\n")


class Buses:
    """Buses asking for a green, as a radio or GPS link from each bus would report them."""

    def __init__(self):
        self.known = set()

    def asking(self):
        """{junction: [signal index of each bus near its next signal]}"""
        self.known.update(v for v in traci.simulation.getDepartedIDList() if v.startswith("bus"))
        self.known.difference_update(traci.simulation.getArrivedIDList())
        out = {}
        for bus in self.known:
            ahead = traci.vehicle.getNextTLS(bus)
            if not ahead or ahead[0][2] > BUS_RANGE:
                continue
            name, index, distance, _ = ahead[0]
            stops = traci.vehicle.getStops(bus, 1)
            if stops:
                edge, lane = stops[0].lane.rsplit("_", 1)
                to_stop = traci.vehicle.getDrivingDistance(bus, edge, stops[0].endPos, int(lane))
                if stops[0].arrival >= 0 or 0 <= to_stop < distance:
                    continue
            out.setdefault(name, []).append(index)
        return out


class Junction:
    """Steps one controller through its stages, one second at a time."""

    def __init__(self, tls, maximum, loops, max_gap, bus=None):
        self.name = tls.getID()
        self.states = [s for _, s in program(tls, STAGES[self.name], maximum)]
        self.maximum, self.loops, self.max_gap = maximum, loops, max_gap
        self.bus = bus or {"extend": 0, "early": False}
        self.stage, self.part, self.elapsed = 0, 0, 0  # part: 0 green, 1 yellow, 2 all-red

    def finished(self, quiet, asking):
        if self.part:
            return self.elapsed >= (YELLOW, ALL_RED)[self.part - 1]
        stage = STAGES[self.name][self.stage]
        if not stage["watch"]:
            return self.elapsed >= PEDESTRIAN
        if self.elapsed < min_green(stage):
            return False
        served = [self.states[3 * self.stage][index] == "G" for index in asking]
        if any(served) and self.bus["extend"]:
            return self.elapsed >= self.maximum[self.stage] + self.bus["extend"]
        if served and not any(served) and self.bus["early"]:
            return True
        gap = min(quiet[loop] for loop in self.loops[self.stage])
        return gap >= self.max_gap or self.elapsed >= self.maximum[self.stage]

    def step(self, quiet, asking=()):
        """Advance one second.

        `quiet` maps detector to seconds since its last vehicle; `asking` lists the signal
        indices of buses asking for a green.
        """
        if self.finished(quiet, asking):
            self.elapsed = 0
            self.part = (self.part + 1) % 3
            if self.part == 0:
                self.stage = (self.stage + 1) % len(self.maximum)
        self.elapsed += 1
        return self.states[3 * self.stage + self.part]


def run(command, plan, agents=(), end=SIM_END):
    """Run SUMO with every junction stepped from here.

    `agents` are controllers with a `name`, `start()` and `step(quiet, asking)`, replacing the
    actuated logic at the junction they are named after.
    """
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    maximum = stage_greens(net, plan)
    controllers = {a.name: a for a in agents}
    for tls in net.getTrafficLights():
        if tls.getID() not in controllers:
            loops = [[name for a in stage["watch"] for name, _, _ in detector_lanes(net, a)]
                     for stage in STAGES[tls.getID()]]
            controllers[tls.getID()] = Junction(tls, maximum[tls.getID()], loops, plan["max_gap"],
                                                 plan.get("bus", {}).get(tls.getID()))
    with open(os.devnull, "w") as quiet_output:
        traci.start(command, stdout=quiet_output)
    try:
        for loop in traci.inductionloop.getIDList():
            traci.inductionloop.subscribe(loop, [tc.LAST_STEP_TIME_SINCE_DETECTION])
        for agent in agents:
            agent.others = [controllers[j] for j in STAGES if j != agent.name]
            agent.start()
        for agent in agents:
            if agent.log is not None:
                agent.watch_exits()
        shown = {}
        buses = Buses() if plan.get("bus") else None
        while traci.simulation.getTime() < end and traci.simulation.getMinExpectedNumber() > 0:
            quiet = {k: v[tc.LAST_STEP_TIME_SINCE_DETECTION]
                     for k, v in traci.inductionloop.getAllSubscriptionResults().items()}
            asking = buses.asking() if buses else {}
            for name, controller in controllers.items():
                state = controller.step(quiet, asking.get(name, ()))
                if shown.get(name) != state:
                    traci.trafficlight.setRedYellowGreenState(name, state)
                    shown[name] = state
            traci.simulationStep()
    finally:
        traci.close()
