"""Checks of `sensors_ai`: untrained it is the sensors, trained it respects the limits, and the
training examples are measured correctly."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dqn
import teamwork
from common import DEMAND_LEVELS
from compare import plan_for
from rl import MAX_GREEN
from signals import STAGES, min_green
from simulate import simulate

KINDS = list(teamwork.SIZE)


def noisy_brain(kind, margin=0.0):
    network = dqn.Network([teamwork.SIZE[kind], 16, 1], np.random.default_rng(1))
    return teamwork.Brain(kind, [[network]], [(0, margin)] * len(DEMAND_LEVELS))


@pytest.mark.parametrize("brain", [teamwork.Brain(), noisy_brain("ai", 1e9)],
                         ids=["untrained", "never sure enough"])
def test_without_a_clear_prediction_it_is_exactly_the_sensors(brain):
    result, early, held = teamwork.run(0.5, 3, brain)
    assert early == held == 0
    assert result == simulate(0.5, 3, plan_for("actuated", 0.5))


@pytest.mark.parametrize("kind", KINDS)
def test_overruled_greens_stay_within_limits(kind, monkeypatch):
    greens = []
    step = teamwork.Overruled.step

    def record(self, quiet, asking=()):
        stage, part, elapsed = self.stage, self.part, self.elapsed
        state = step(self, quiet, asking)
        if part == 0 and self.part == 1:
            greens.append((self.name, stage, elapsed))
        return state

    monkeypatch.setattr(teamwork.Overruled, "step", record)
    _, early, held = teamwork.run(0.5, 3, noisy_brain(kind))
    assert early + held > 0 and len(greens) > 100
    for name, stage, green in greens:
        if STAGES[name][stage]["watch"]:
            assert min_green(STAGES[name][stage]) <= green <= MAX_GREEN
        else:
            assert green == 15


def test_saved_brain_gives_the_same_answers(tmp_path):
    brain = noisy_brain("ai", 0.2)
    brain.save(tmp_path / "brain.npz")
    again = teamwork.Brain.load(tmp_path / "brain.npz")
    seen = np.random.default_rng(0).random(teamwork.SIZE["ai"])
    assert again.kind == "ai" and again.plan == [[0, 0.2]] * len(DEMAND_LEVELS)
    assert again.gain(0, seen) == pytest.approx(brain.gain(0, seen), rel=1e-5)
