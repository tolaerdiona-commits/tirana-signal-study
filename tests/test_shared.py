import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dqn  # noqa: E402
import shared  # noqa: E402
import signals  # noqa: E402
from compare import plan_for  # noqa: E402
from simulate import simulate  # noqa: E402


def networks(tmp_path):
    paths = {}
    for i, j in enumerate(signals.STAGES):
        paths[j] = str(tmp_path / f"{j}.npz")
        dqn.Network([shared.input_size(j), 8, 2], np.random.default_rng(i)).save(paths[j])
    return paths


@pytest.mark.parametrize("scale", [0.4, 0.5])  # the two ways a tuned plan stores its maxima
def test_no_overrides_is_exactly_sensor_based(tmp_path, scale):
    expected = simulate(scale, 3, plan_for("actuated", scale))
    got, rates = shared.run(scale, 3, networks(tmp_path), margin=float("inf"))
    assert got == expected
    assert rates == dict.fromkeys(signals.STAGES, 0.0)


def test_overrides_change_the_signals(tmp_path):
    expected = simulate(0.3, 3, plan_for("actuated", 0.5))
    got, rates = shared.run(0.3, 3, networks(tmp_path), margin=float("-inf"), level=0.5)
    assert got != expected
    assert rates == dict.fromkeys(signals.STAGES, 1.0)


def test_team_reward_is_shared_and_negative():
    nets = {j: dqn.Network([shared.input_size(j), 8, 2], np.random.default_rng(0))
            for j in signals.STAGES}
    played = shared.episode((nets, 0.6, 5, 1.0))
    rewards = [p[2] for p in played]
    assert all(r.sum() < 0 for r in rewards)
    assert all(set(p[1]) == {0, 1} for p in played)
