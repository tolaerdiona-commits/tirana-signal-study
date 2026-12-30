"""Checks of version 2 of the AI that works with the sensors (needs libsumo)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fast  # noqa: E402

if not fast.FAST:
    pytest.skip("libsumo is not installed", allow_module_level=True)

import lookahead  # noqa: E402
import teamwork  # noqa: E402
from common import DEMAND_LEVELS  # noqa: E402
from compare import plan_for  # noqa: E402
from simulate import simulate  # noqa: E402


def test_copies_do_not_disturb_the_run(monkeypatch):
    """Trying choices in copies leaves the original run exactly as it was."""
    monkeypatch.setattr(lookahead.Lessons, "ASK", {True: 0.02, False: 0.002})
    lab = lookahead.Lessons(0.4, 301)
    result, _ = lab.play(teamwork.Brain())
    assert lab.found
    assert result == simulate(0.4, 301, plan_for("actuated", 0.4))


def test_extreme_traffic_is_left_to_the_sensors():
    file = lookahead.FOLDER / "chosen.npz"
    plan = teamwork.Brain.load(file).plan
    assert all(p is None for x, p in zip(DEMAND_LEVELS, plan) if x > 1.0)
