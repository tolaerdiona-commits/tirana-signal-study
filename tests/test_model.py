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


def test_network_gradients_match_finite_differences():
    import dqn
    import numpy as np

    rng = np.random.default_rng(0)
    net = dqn.Network([5, 8, 8, 2], rng)
    x, weight = rng.normal(size=(6, 5)), rng.normal(size=(6, 2))
    _, inputs = net.forward(x)
    grads = net.gradients(inputs, weight)
    for k, layer in enumerate(net.layers):
        for p, g in zip(layer, grads[k]):
            i = tuple(rng.integers(0, n) for n in p.shape)
            keep = p[i]
            p[i] = keep + 1e-6
            up = (net(x) * weight).sum()
            p[i] = keep - 1e-6
            down = (net(x) * weight).sum()
            p[i] = keep
            assert g[i] == pytest.approx((up - down) / 2e-6, abs=1e-5)


def test_dqn_learns_a_simple_choice():
    import dqn
    import numpy as np

    rng = np.random.default_rng(0)
    learner = dqn.Learner(1, 2, 0, rate=3e-3, hidden=16)
    for _ in range(600):  # action 1 pays when the input is positive, action 0 otherwise
        s, a = rng.uniform(-1, 1, (64, 1)), rng.integers(0, 2, 64)
        r = ((s[:, 0] > 0) == (a == 1)).astype(float)
        learner.learn((s, a, r, np.zeros(64), s))
    s = np.array([[-0.5], [0.5]])
    assert list(learner.online(s).argmax(1)) == [0, 1]


def test_bus_priority_rules(net):
    """A bus with green may hold it past the maximum; a bus without it ends the stage early."""
    import actuated

    maximum = [30, 30, 30, 30]
    tls = next(t for t in net.getTrafficLights() if t.getID() == "J3_elbasan")
    loops = [["x"]] * 4

    def first_green(served, quiet):
        j = actuated.Junction(tls, maximum, loops, 3, {"extend": 10, "early": True})
        light = next(i for i, c in enumerate(j.states[0]) if (c == "G") == served)
        seconds = 0
        while j.part == 0:
            j.step({"x": quiet}, [light])
            seconds += j.part == 0
        return seconds

    assert first_green(True, 0) == 40
    assert first_green(False, 0) == signals.MIN_GREEN


def test_reward_weights_match_the_score(net):
    """Summed over the expected vehicles, weight x delay is proportional to the score."""
    import rl

    delays = {way: 10.0 * k for k, way in enumerate(ENTRIES.values(), 1)}
    for bus_priority in (False, True):
        car, bus = rl.weights(net, 0.7, bus_priority)
        cars = dict.fromkeys(car, 0.0)
        for edges, flow in make_demand.car_flows(net):
            cars[edges[0].split("#")[0]] += 0.7 * flow
        buses = dict.fromkeys(car, 0.0)
        for b in make_demand.read("buses.csv"):
            if 0 <= int(b["time_s"]) - rl.START_CLOCK < rl.DEMAND_END:
                buses[b["from_way"]] += 3600 / rl.DEMAND_END
        n = sum(cars.values()) + sum(buses.values())
        total = sum(delays[w] * (cars[w] * car[w] + buses[w] * bus[w]) for w in car) / n
        result = {f"delay_{k}_s": delays[w] for k, w in ENTRIES.items()}
        result["all_delay_s"] = sum(delays[w] * (cars[w] + buses[w]) for w in car) / n
        result["bus_delay_s"] = sum(delays[w] * buses[w] for w in car) / sum(buses.values())
        assert total == pytest.approx(simulate.score(result, bus_priority), abs=0.1)


def test_corridor_agents_collect_experience():
    import numpy as np

    import dqn
    import rl
    import train_corridor

    networks = {j: dqn.Network([rl.Agent.input_size(j, True, connected=True), 8, 2],
                               np.random.default_rng(0)) for j in signals.STAGES}
    played = train_corridor.episode((networks, 0.3, 5, 1.0, True))
    for j, (states, actions, rewards, discounts, _) in zip(networks, played):
        assert states.shape == (len(actions), rl.Agent.input_size(j, True, connected=True))
        assert set(actions) == {0, 1} and rewards.sum() > 0
        assert 0 < discounts.min() and discounts.max() < 1
