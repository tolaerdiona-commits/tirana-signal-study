"""Checks of `sensors_ai`: untrained it is the sensors, trained it respects the limits."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import teamwork
from common import DEMAND_LEVELS
from compare import plan_for
from rl import MAX_GREEN
from signals import STAGES, min_green
from simulate import simulate


@pytest.mark.parametrize("kind", ["ai", "static"])
def test_untrained_is_exactly_the_sensors(kind):
    result, changed = teamwork.run(0.5, 3, np.zeros(teamwork.SHAPE[kind]), kind)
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
    weights = np.random.default_rng(1).normal(0, 1.0, teamwork.SHAPE[kind])
    _, changed = teamwork.run(0.5, 3, weights, kind)
    assert changed > 0 and len(seen) > 100
    for name, stage, green in seen:
        if STAGES[name][stage]["watch"]:
            assert min_green(STAGES[name][stage]) <= green <= MAX_GREEN + 1
        else:
            assert green == 15


def test_static_uses_the_shift_of_its_own_level():
    weights = np.zeros(teamwork.SHAPE["static"])
    weights[:, DEMAND_LEVELS.index(1.0)] = 1.0
    assert teamwork.run(0.5, 3, weights, "static")[1] == 0
