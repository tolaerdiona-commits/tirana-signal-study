"""Fixed-time signal plans, built from stages defined by approach.

Stages: J1 has 3 and J3 has 4, the phase counts Syla and Lala (2026) report for these
junctions as we identify them. Stage contents are our ASSUMPTION. Green is shared in
proportion to each stage's busiest lane (Webster's rule) within a 120 s cycle.
"""
import sumolib

from common import NET, car_lanes
from make_demand import car_flows

CYCLE = 120
YELLOW, ALL_RED, MIN_GREEN = 3, 1, 12
PEDESTRIAN = 15  # J2 stage with all vehicles stopped: ESTIMATE

STAGES = {
    "J1_boulevard": [
        ["469955589#0", "245454181#0"],     # Bajram Curri and Zhan d'Ark
        ["458516557", "469773338"],         # Boulevard northbound, both halves
        ["1198776207", "469773340"],        # Boulevard southbound, both halves
    ],
    "J2_church": [
        ["554135070#0", "295121379"],
        ["-4042272", "295121379"],          # Papa Gjon Pali II
        [],                                 # pedestrians
    ],
    "J3_elbasan": [
        ["256333136#0", "295121389#0"],     # Bajram Curri, clearing over the bridge
        ["256334739", "295121389#0"],       # Elbasan Street northbound
        ["514198842", "469432609#0"],       # Zhan d'Ark, clearing over the bridge
        ["229347201#0", "469432609#0"],     # G. W. Bush Street southbound
    ],
}


def lane_loads(net):
    """Vehicles per hour on each edge's busiest car lane at 100% demand.

    Traffic spreads evenly over the lanes that allow its next turn, so an edge with a
    crowded turning lane is not hidden by its emptier lanes.
    """
    total, turning = {}, {}
    for edges, flow in car_flows(net):
        for here, following in zip(edges, [*edges[1:], None]):
            total[here] = total.get(here, 0) + flow
            if following:
                turning[here, following] = turning.get((here, following), 0) + flow
    load = {e: f / car_lanes(net.getEdge(e)) for e, f in total.items()}
    for (here, following), flow in turning.items():
        lanes = {c.getFromLane().getIndex()
                 for c in net.getEdge(here).getOutgoing()[net.getEdge(following)]
                 if c.getFromLane().allows("passenger")}
        load[here] = max(load[here], flow / len(lanes))
    return load


def greens(stages, load):
    lost = len(stages) * (YELLOW + ALL_RED)
    fixed = {i: PEDESTRIAN for i, s in enumerate(stages) if not s}
    share = {i: max(load.get(e, 0) for e in s[:1]) for i, s in enumerate(stages) if s}
    free = CYCLE - lost - sum(fixed.values())
    out = {i: max(MIN_GREEN, round(free * v / sum(share.values()))) for i, v in share.items()}
    out[max(out, key=out.get)] += free - sum(out.values())  # absorb rounding
    return [({**out, **fixed})[i] for i in range(len(stages))]


def program(tls, stages, green):
    size = 1 + max(c[2] for c in tls.getConnections())
    source = {}
    for lane_in, _, index in tls.getConnections():
        source[index] = lane_in.getEdge().getID()
    known = {e for s in stages for e in s}
    if set(source.values()) != known:
        raise ValueError(f"{tls.getID()}: approaches differ {set(source.values()) ^ known}")

    def state(stage):
        return ["G" if source.get(i) in stage else "r" for i in range(size)]

    phases = []
    for k, stage in enumerate(stages):
        now, following = state(stage), state(stages[(k + 1) % len(stages)])
        ending = [a == "G" and b == "r" for a, b in zip(now, following)]
        phases.append((green[k], "".join(now)))
        phases.append((YELLOW, "".join("y" if e else a for a, e in zip(now, ending))))
        phases.append((ALL_RED, "".join("r" if e else a for a, e in zip(now, ending))))
    return phases


def write(target):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    load = lane_loads(net)
    with open(target, "w") as f:
        f.write("<additional>\n")
        for tls in net.getTrafficLights():
            stages = STAGES[tls.getID()]
            f.write(f'  <tlLogic id="{tls.getID()}" type="static" programID="fixed" offset="0">\n')
            for duration, state in program(tls, stages, greens(stages, load)):
                f.write(f'    <phase duration="{duration}" state="{state}"/>\n')
            f.write("  </tlLogic>\n")
        f.write("</additional>\n")
