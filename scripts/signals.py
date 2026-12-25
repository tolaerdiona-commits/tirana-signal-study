"""Signal stages and fixed-time plans.

J3's four stages follow Figure 5 of Syla and Lala (2026). They report three stages
for J1 without describing them; we ASSUME J3's pattern without its second stage. All of J2
is our ASSUMPTION. Green is shared in
proportion to each stage's busiest lane (Webster's rule) within a 120 s cycle.
"""
import sumolib

from common import NET, car_lanes
from make_demand import car_flows

CYCLE = 120
YELLOW, ALL_RED, MIN_GREEN = 3, 1, 12
MIN_CLEARANCE = 6  # for stages that only empty a bridge
PEDESTRIAN = 15  # J2 stage with all vehicles stopped: ESTIMATE

# Each stage lists what is green ("road" or "road>next road" for one movement) and which
# approaches decide its length. The bridges inside J1 and J3 decide only the stage that
# empties them.
_J3_SOUTHBOUND, _J3_NORTHBOUND = "469432609#0", "295121389#0"
STAGES = {
    "J1_boulevard": [
        # Boulevard, both directions; the bridge lets only through traffic go
        {"green": ["733048023#0", "1198776207", "469773338>458516562#1",
                   "469773340>37233867#1"], "watch": ["733048023#0", "1198776207"]},
        # both left turns leave the bridge
        {"green": ["469773338", "469773340"],
         "watch": ["469773338>458516472#1", "469773340>469779164#2"], "min": MIN_CLEARANCE},
        # ring road, both directions
        {"green": ["469955589#0", "245454181#0"], "watch": ["469955589#0", "245454181#0"]},
    ],
    "J2_church": [
        {"green": ["554135070#0", "295121379"], "watch": ["554135070#0"]},
        {"green": ["-4042272", "295121379"], "watch": ["-4042272"]},
        {"green": [], "watch": []},  # pedestrians
    ],
    "J3_elbasan": [
        # both side streets; the bridge lets only through traffic go
        {"green": ["229347201#0", "256334739", f"{_J3_SOUTHBOUND}>458516464#1",
                   f"{_J3_NORTHBOUND}>727918248#1"], "watch": ["229347201#0"]},
        # Elbasan Street continues, with the bridge's left turn to Zhan d'Ark
        {"green": ["256334739", f"{_J3_SOUTHBOUND}>458516464#1", _J3_NORTHBOUND],
         "watch": ["256334739"]},
        # both left turns leave the bridge
        {"green": [_J3_SOUTHBOUND, _J3_NORTHBOUND],
         "watch": [f"{_J3_SOUTHBOUND}>554135063", f"{_J3_NORTHBOUND}>295121379"],
         "min": MIN_CLEARANCE},
        # ring road, both directions
        {"green": ["256333136#0", "514198842"], "watch": ["256333136#0", "514198842"]},
    ],
}


def min_green(stage):
    return stage.get("min", MIN_GREEN)


def lane_loads(net):
    """Vehicles per hour on the busiest car lane of each edge and movement at 100% demand.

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
        load[f"{here}>{following}"] = flow / len(lanes)
        load[here] = max(load[here], flow / len(lanes))
    return load


def stage_loads(stages, load):
    """Busiest-lane load each stage must serve.

    An approach already green in the stage before only counts for what that stage left over.
    """
    out = []
    for k, stage in enumerate(stages):
        need = 0
        for approach in stage["watch"]:
            earlier = out[k - 1] if k and approach in stages[k - 1]["green"] else 0
            need = max(need, load.get(approach, 0) - earlier)
        out.append(need)
    return out


def greens(stages, load, cycle=CYCLE, weights=None):
    """Green seconds per stage. `weights` scales each stage's share (default 1)."""
    weights = weights or [1] * len(stages)
    need = [n * w for n, w in zip(stage_loads(stages, load), weights)]
    least = [min_green(s) if s["watch"] else PEDESTRIAN for s in stages]
    timed = [i for i, s in enumerate(stages) if s["watch"]]
    free = cycle - len(stages) * (YELLOW + ALL_RED) - sum(
        least[i] for i in range(len(stages)) if i not in timed)
    spare = free - sum(least[i] for i in timed)
    if spare < 0:
        raise ValueError(f"a {cycle} s cycle is too short for {len(stages)} stages")
    total = sum(need) or 1
    ideal = {i: max(0, free * need[i] / total - least[i]) for i in timed}
    scale = spare / (sum(ideal.values()) or 1)
    out = list(least)
    for i in timed:
        out[i] += int(ideal[i] * scale)
    out[max(ideal, key=ideal.get)] += cycle - len(stages) * (YELLOW + ALL_RED) - sum(out)
    return out


def program(tls, stages, green):
    size = 1 + max(c[2] for c in tls.getConnections())
    source = {}
    for lane_in, lane_out, index in tls.getConnections():
        here, following = lane_in.getEdge().getID(), lane_out.getEdge().getID()
        source[index] = {here, f"{here}>{following}"}
    unknown = {m for s in stages for m in s["green"]} - set().union(*source.values())
    if unknown:
        raise ValueError(f"{tls.getID()}: no such movement {unknown}")

    def state(stage):
        return ["G" if source.get(i, set()) & set(stage["green"]) else "r"
                for i in range(size)]

    phases = []
    for k, stage in enumerate(stages):
        now, following = state(stage), state(stages[(k + 1) % len(stages)])
        ending = [a == "G" and b == "r" for a, b in zip(now, following)]
        phases.append((green[k], "".join(now)))
        phases.append((YELLOW, "".join("y" if e else a for a, e in zip(now, ending))))
        phases.append((ALL_RED, "".join("r" if e else a for a, e in zip(now, ending))))
    return phases


def stage_greens(net, plan):
    """Green seconds per junction and stage. For an actuated plan these are the maximums."""
    if "max_greens" in plan:
        return plan["max_greens"]
    load = lane_loads(net)
    cycle = plan.get("max_cycle") or plan.get("cycle", CYCLE)
    return {j: greens(stages, load, cycle, plan.get("weights", {}).get(j))
            for j, stages in STAGES.items()}


def write(target, plan=None):
    """Write the signal programs for a plan.

    plan = {"type": "fixed", "cycle": s, "weights": {junction: [...]}, "offsets": {junction: s}}
    plan = {"type": "actuated", "max_cycle": s, "max_gap": s}, or "max_greens":
           {junction: [...]} in place of "max_cycle"   (driven by actuated.py)
    The default plan is the untuned 120 s baseline.
    """
    plan = plan or {"type": "fixed"}
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    green = stage_greens(net, plan)
    with open(target, "w") as f:
        f.write("<additional>\n")
        for tls in net.getTrafficLights():
            name = tls.getID()
            offset = plan.get("offsets", {}).get(name, 0)
            f.write(f'  <tlLogic id="{name}" type="static" programID="study" '
                    f'offset="{offset}">\n')
            for duration, state in program(tls, STAGES[name], green[name]):
                f.write(f'    <phase duration="{duration}" state="{state}"/>\n')
            f.write("  </tlLogic>\n")
        f.write("</additional>\n")
