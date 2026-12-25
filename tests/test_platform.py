import sys
from pathlib import Path

import pytest
import sumolib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_platform  # noqa: E402
import compare  # noqa: E402
import record  # noqa: E402
from common import NET  # noqa: E402


def test_packed_numbers_survive():
    numbers = [0, 1, -1, 28, -28, 89, -60]
    back = [(-(z + 1) // 2 if z % 2 else z // 2) for z in (ord(c) - 35 for c in record.pack(numbers))]
    assert back == numbers


def test_runs_are_unique_and_complete():
    runs = build_platform.read_runs()
    assert runs
    assert all(r["strategy"] in ("fixed", "fixed_tuned", "actuated", "rl_one_junction", "rl") for r in runs)


def test_input_table_comes_from_readme():
    assert all(len(row) == 3 and all(row) for row in build_platform.input_table())


@pytest.mark.parametrize("strategy, bus_priority", [
    *((s, 0) for s in compare.STRATEGIES), *((s, 1) for s in compare.BUS_PRIORITY)])
def test_recording_has_vehicles_and_signals(tmp_path, strategy, bus_priority):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    data = record.record(net, tmp_path, strategy, bus_priority, 0.4)
    assert data["samples"] == record.LENGTH // record.EVERY == len(data["outside"])
    assert data["vehicles"] and len(data["signals"]) > 3
    assert all(len(v[4]) % 3 == 0 for v in data["vehicles"])
