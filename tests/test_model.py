import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import sumolib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import make_demand  # noqa: E402
import simulate  # noqa: E402
import signals  # noqa: E402
from common import ENTRIES, EXITS, NET, find_edge  # noqa: E402


@pytest.fixture(scope="module")
def net():
    return sumolib.net.readNet(str(NET), withPrograms=True)


def test_every_flow_has_a_route(net):
    assert make_demand.car_flows(net)
    for way in [*ENTRIES.values(), *EXITS.values()]:
        find_edge(net, way)


def test_no_conflicting_greens(net):
    load = signals.lane_loads(net)
    for tls in net.getTrafficLights():
        stages = signals.STAGES[tls.getID()]
        phases = signals.program(tls, stages, signals.greens(stages, load))
        links = [(a.getEdge().getToNode(), a.getEdge().getID(), i,
                  a.getEdge().getToNode().getLinkIndex(
                      next(c for c in a.getOutgoing() if c.getToLane() == b)))
                 for a, b, i in tls.getConnections()]
        for _, state in phases:
            for node, edge, i, k in links:
                for node2, edge2, j, m in links:
                    if node == node2 and (edge, i) != (edge2, j) and state[i] == state[j] == "G":
                        assert not node.areFoes(k, m), (tls.getID(), edge, edge2, state)


def test_cycle_length(net):
    load = signals.lane_loads(net)
    for tls in net.getTrafficLights():
        stages = signals.STAGES[tls.getID()]
        phases = signals.program(tls, stages, signals.greens(stages, load))
        assert sum(d for d, _ in phases) == signals.CYCLE


def test_demand_is_reproducible(tmp_path):
    for name, seed in (("a", 1), ("b", 1), ("c", 2)):
        make_demand.write(tmp_path / name, 0.6, seed)
    a, b, c = ((tmp_path / n).read_text() for n in "abc")
    assert a == b != c


def test_delay_counts_time_held_outside_network():
    trip = ET.fromstring('<tripinfo timeLoss="10" departDelay="90"/>')
    assert simulate.delay(trip) == 100


def test_small_run_completes():
    r = simulate.simulate(0.3, 1)
    assert r["cars"] > 0 and r["buses"] > 0
    assert r["unfinished"] == r["teleports"] == r["collisions"] == 0


def test_actuated_stage_limits(net):
    """A stage ends at its minimum with no traffic and at its maximum with steady traffic."""
    import actuated

    plan = {"type": "actuated", "max_cycle": 120, "max_gap": 3}
    maximum = signals.stage_greens(net, plan)
    for tls in net.getTrafficLights():
        stages = signals.STAGES[tls.getID()]
        loops = [["x"] for _ in stages]
        for quiet, expected in ((99, [signals.min_green(s) if s["watch"] else signals.PEDESTRIAN
                                      for s in stages]), (0, maximum[tls.getID()])):
            j = actuated.Junction(tls, maximum[tls.getID()], loops, plan["max_gap"])
            lengths = [0] * len(stages)
            for _ in range(sum(expected) + 4 * len(stages)):
                j.step({"x": quiet})
                if j.part == 0:
                    lengths[j.stage] += 1
            assert lengths == expected


def test_guess_factor_leaves_published_volumes_alone(net):
    rows = {r["entry"]: r for r in make_demand.read("car_demand_provisional.csv")}
    base = sum(float(r["veh_per_hour"]) for r in rows.values())
    guessed = sum(float(r["veh_per_hour"]) for r in rows.values() if r["source"] == "guess")
    total = sum(v for _, v in make_demand.car_flows(net, 1.25))
    assert total == pytest.approx(base + 0.25 * guessed)
