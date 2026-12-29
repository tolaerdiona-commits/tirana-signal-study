"""Checks of `sensors_ai`: untrained it is the sensors, trained it respects the limits."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import teamwork
import train_teamwork as train
from common import DEMAND_LEVELS
from compare import plan_for
from rl import MAX_GREEN
from signals import STAGES, min_green
from simulate import simulate


@pytest.mark.parametrize("kind", ["ai", "static"])
def test_untrained_is_exactly_the_sensors(kind):
    result, changed = teamwork.run(0.5, 3, teamwork.new_network(kind, 1))
    assert changed == 0
    assert result == simulate(0.5, 3, plan_for("actuated", 0.5))


@pytest.mark.parametrize("kind", ["ai", "static"])
def test_adjusted_greens_stay_within_limits(kind, monkeypatch):
    seen = []
    step = teamwork.Adjusted.step

    def record(self, quiet, asking=()):
        before = self.stage, self.part, self.elapsed
        state = step(self, quiet, asking)
        if before[1] == 0 and self.part == 1:
            seen.append((self.name, before[0], before[2]))
        return state

    monkeypatch.setattr(teamwork.Adjusted, "step", record)
    network = teamwork.new_network(kind, 1)
    network.layers[-1][0][:] = np.random.default_rng(1).normal(0, 1, network.layers[-1][0].shape)
    _, changed = teamwork.run(0.5, 3, network)
    assert changed > 0 and len(seen) > 100
    for name, stage, green in seen:
        if STAGES[name][stage]["watch"]:
            assert min_green(STAGES[name][stage]) <= green <= MAX_GREEN + 1
        else:
            assert green == 15


def test_static_uses_the_shift_of_its_own_level():
    network = teamwork.new_network("static", 1)
    network.layers[0][0][DEMAND_LEVELS.index(1.0)::len(DEMAND_LEVELS)] = 1.0
    assert teamwork.run(0.5, 3, network)[1] == 0


@pytest.mark.parametrize("kind", ["ai", "static"])
def test_learning_prefers_the_shift_that_pays(kind):
    """Made-up decisions where longer greens pay: the first output must rise."""
    rng = np.random.default_rng(0)
    actor = teamwork.new_network(kind, 1)
    critic = train.dqn.Network([4, 8, 1], rng)
    seen = np.zeros((400, teamwork.SIZE[kind]))
    seen[:, 0] = 1
    shifts = rng.normal(0, 0.3, (400, 2))
    states = np.zeros((401, 4))
    rewards = np.append(shifts[:, 0], 0)
    lot = [(np.arange(400) * 5.0, seen, shifts, states, rewards)]
    train.learn(actor, critic, (train.Adam(actor), train.Adam(critic)), [lot] * 5, 0.3, 1e-2, rng)
    longer, wider = actor(seen[:1])[0]
    assert longer > 0.02 and abs(wider) < longer
