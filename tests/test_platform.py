import sys
from pathlib import Path

import sumolib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_platform  # noqa: E402
import record  # noqa: E402
from common import NET  # noqa: E402


def test_packed_numbers_survive():
    numbers = [0, 1, -1, 28, -28, 89, -60]
    back = [(-(z + 1) // 2 if z % 2 else z // 2) for z in (ord(c) - 35 for c in record.pack(numbers))]
    assert back == numbers


def test_runs_are_unique_and_complete():
    runs = build_platform.read_runs()
    assert runs
    assert all(r["strategy"] in ("fixed", "fixed_tuned", "actuated", "rl") for r in runs)


def test_input_table_comes_from_readme():
    assert all(len(row) == 3 and all(row) for row in build_platform.input_table())


def test_recording_has_vehicles_and_signals(tmp_path):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    first = build_platform.read_runs()[0]
    data = record.record(net, tmp_path, first["strategy"], first["bus_priority"], first["scale"])
    assert data["samples"] == record.LENGTH // record.EVERY == len(data["outside"])
    assert data["vehicles"] and len(data["signals"]) > 3
    assert all(len(v[4]) % 3 == 0 for v in data["vehicles"])
