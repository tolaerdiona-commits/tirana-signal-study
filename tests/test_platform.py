import json
import re
import sys
from pathlib import Path

import pytest
import sumolib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_platform  # noqa: E402
import compare  # noqa: E402
import record  # noqa: E402
from common import NET  # noqa: E402

PLATFORM = build_platform.ROOT / "platform"
PAGE = (PLATFORM / "index.html").read_text(encoding="utf-8")


def test_packed_numbers_survive():
    numbers = [0, 1, -1, 28, -28, 89, -60]
    back = [(-(z + 1) // 2 if z % 2 else z // 2) for z in (ord(c) - 35 for c in record.pack(numbers))]
    assert back == numbers


def js(path):
    """The data inside a `platform.something({...});` file."""
    text = (PLATFORM / path).read_text(encoding="utf-8")
    return json.loads(text[text.index("(") + 1:text.rindex(")")])


def words():
    """The visible text of the page, without tags."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", PAGE))


def rows(name, **want):
    return [r for r in build_platform.read(name) if all(r[k] == v for k, v in want.items())]


def average(metric, strategy, scale="1.0"):
    row, = rows("summary.csv", strategy=strategy, bus_priority="0", scale=scale)
    return round(float(row[metric]))


def test_page_data_matches_results():
    assert js("data/study.js") == build_platform.study()


def test_summary_has_each_case_once():
    keys = [(r["s"], r["x"]) for r in build_platform.study()["summary"]]
    assert keys and len(set(keys)) == len(keys)
    assert all(s in compare.STRATEGIES for s, _, _ in build_platform.cases())


def test_every_case_has_a_recording():
    wanted = {record.name(*case) for case in build_platform.cases()}
    assert {f.stem for f in (PLATFORM / "data" / "replay").glob("*.js")} == wanted


def test_files_named_on_the_page_exist():
    named = set(re.findall(r'(?:src|href|poster)="((?!https?:|#)[^"]+)"', PAGE))
    films = {n for pair in re.findall(r'data-film="(\w+)"(?: data-phone="([\w-]+)")?', PAGE)
             for n in pair if n}
    named |= {f"media/{n}.{kind}" for n in films for kind in ("webm", "mp4")}
    named |= {f"media/{part}-{j}.webp" for part in ("tile", "over") for j in ("j1", "j2", "j3")}
    assert len(films) == 7
    assert [n for n in sorted(named) if not (PLATFORM / n).is_file()] == []


def test_headline_still_true():
    """The page says the AI never clearly beat the sensors on average delay."""
    ai = [d for d in build_platform.study()["diff"]
          if d["s"].startswith("rl") and d["m"] == "all_delay_s"]
    assert ai and all(d["hi"] >= 0 for d in ai)


def test_bus_section_still_true():
    text = words()
    before, after = average("bus_delay_s", "actuated"), average("bus_delay_s", "rl_corridor")
    assert f"bus delay from {before} to {after} seconds" in text
    assert (f"waited {average('all_delay_s', 'rl_corridor')} seconds, "
            f"compared with {average('all_delay_s', 'actuated')} with sensors") in text
    low = [d for d in build_platform.study()["diff"]
           if d["s"] == "rl_corridor" and d["m"] == "bus_delay_s" and d["x"] <= 0.7]
    assert len(low) == 4 and all(d["lo"] > 0 for d in low)
    timer, = rows("differences.csv", strategy="rl_corridor", compared_with="fixed_tuned",
                  metric="bus_delay_s", scale="1.0", bus_priority="0", compared_bus_priority="0")
    assert float(timer["low_s"]) <= 0 <= float(timer["high_s"])


def test_pilot_numbers_still_true():
    report = (build_platform.RESULTS / "pilot_shared" / "README.md").read_text(encoding="utf-8")
    assert "Score 1.10 or lower | **Failed** (1.68)" in report
    assert "scored 1.68 times" in words() and "needed 1.10" in words()


def test_ride_counter_matches_recording():
    """The counter beside the ride film counts the filmed vehicle's time at a standstill."""
    source = (build_platform.ROOT / "films" / "shoot.cjs").read_text(encoding="utf-8")
    name, number = re.search(r'RIDER = \{ recording: "([^"]+)", vehicle: (\d+) \}', source).groups()
    data = js(f"data/replay/{name}.js")
    steps = [(-(z + 1) // 2 if z % 2 else z // 2)
             for z in (ord(c) - 35 for c in data["vehicles"][int(number)][4])]
    moves = list(zip(steps[::3], steps[1::3]))
    standing = sum(m == (0, 0) for m in moves[1:]) * data["every"]
    assert abs(js("data/ride.js")[-1][0] - standing) <= data["every"]


@pytest.mark.parametrize("strategy, bus_priority", [
    *((s, 0) for s in compare.STRATEGIES), *((s, 1) for s in compare.BUS_PRIORITY)])
def test_recording_has_vehicles_and_signals(tmp_path, strategy, bus_priority):
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    data = record.record(net, tmp_path, strategy, bus_priority, 0.4)
    assert data["samples"] == record.LENGTH // record.EVERY == len(data["outside"])
    assert data["vehicles"] and len(data["signals"]) > 3
    assert all(len(v[4]) % 3 == 0 for v in data["vehicles"])
