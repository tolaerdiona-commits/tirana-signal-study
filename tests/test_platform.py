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
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"</?mark[^>]*>", "", PAGE)))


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


def test_game_lanes_match_the_network():
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    game = js("data/game.js")
    assert game == build_platform.game(net)
    for r in game["routes"]:
        assert r["before"][-2:] == r["after"][:2]         # the path is whole at the stop line
        assert r["from"] in game["bars"][r["side"]]


def test_files_named_on_the_page_exist():
    named = set(re.findall(r'(?:src|href|poster)="((?!https?:|#)[^"]+)"', PAGE))
    films = {n for pair in re.findall(r'data-film="(\w+)"(?: data-phone="([\w-]+)")?', PAGE)
             for n in pair if n}
    named |= {f"media/{n}.{kind}" for n in films for kind in ("webm", "mp4")}
    named |= {f"media/{part}-{j}.webp" for part in ("tile", "over") for j in ("j1", "j2", "j3")}
    assert len(films) == 10
    assert [n for n in sorted(named) if not (PLATFORM / n).is_file()] == []


def against(versus, strategy, metric="all_delay_s"):
    """Differences by traffic level, from the data the page reads."""
    return {d["x"]: d for d in build_platform.study()["diff"]
            if (d["v"], d["s"], d["m"]) == (versus, strategy, metric)}


def test_timer_differences_match_the_report():
    """The page works these out itself. Where report.py has them too, they must agree."""
    seen = 0
    for r in rows("differences.csv", compared_with="fixed"):
        if r["metric"] in build_platform.COMPARED:
            d = against("fixed", build_platform.label(r), r["metric"])[float(r["scale"])]
            assert [d["d"], d["lo"], d["hi"], d["pct"], d["locked"], d["out"]] == [
                float(r["difference_s"]), float(r["low_s"]), float(r["high_s"]),
                float(r["difference_pct"]), int(r["locked_runs"]), int(r["outside_training"])]
            seen += 1
    assert seen == 32


def test_sensors_beat_the_ordinary_timer_everywhere():
    text, sensors = words(), against("fixed", "actuated")
    assert len(sensors) == 8 and all(d["hi"] < 0 for d in sensors.values())
    others = [d for s in ("rl_one_junction", "rl_one_junction+bus", "rl_corridor")
              for d in against("actuated", s).values()]
    timer = rows("differences.csv", strategy="actuated", bus_priority="0", metric="all_delay_s",
                 compared_with="fixed_tuned")
    assert len(timer) == 8 and all(float(r["low_s"]) <= 0 for r in timer)
    assert all(d["hi"] >= 0 for d in others)        # "nothing else we tested clearly beat them"
    tuned = against("fixed", "fixed_tuned")
    assert f"road sensors cut average delay by {-sensors[1]['pct']:.0f}% compared" in text
    assert f"cut delay by {-tuned[0.4]['pct']:.0f}% in the lightest traffic, as much as" in text
    assert round(tuned[0.4]["pct"]) == round(sensors[0.4]["pct"])
    assert (f"it managed {-tuned[1]['pct']:.0f}%, and the sensors "
            f"{-sensors[1]['pct']:.0f}%") in text


def test_what_the_page_says_about_the_ai():
    text = words()
    mixed = [d for x, d in against("fixed", "rl_one_junction").items() if x <= 1]
    assert all(d["hi"] < 0 for d in mixed)
    cuts = [round(-d["pct"]) for d in mixed]
    assert f"was {min(cuts)} to {max(cuts)}% lower at every level up to full traffic" in text
    for ai in ("rl_one_junction", "rl_one_junction+bus", "rl_corridor"):
        assert all(d["hi"] >= 0 for d in against("actuated", ai).values())
    worse = against("actuated", "rl_one_junction")[1]
    assert worse["lo"] > 0 and f"Elbasan Street added {worse['pct']:.0f}%" in text
    three = against("fixed", "rl_corridor")[1]
    assert three["lo"] <= 0 <= three["hi"]          # "about as slow as with the ordinary timer"


def test_ai_with_sensors_section_still_true():
    text, levels = words(), {r["x"]: r for r in build_platform.teamwork()}
    assert js("data/teamwork.js") == list(levels.values()) and len(levels) == 8
    low = [x for x in levels if x <= 1]
    new, old, sensors = ({float(r["scale"]): r for r in
                          build_platform.read("sensors_ai_v2/summary.csv") if r["strategy"] == s}
                         for s in ("ai_v2", "ai_v1", "actuated"))
    assert all(levels[x][s]["locked"] == 0 for x in low for s in ("fixed", "actuated", "ai"))
    cuts = [round(100 * (1 - levels[x]["ai"]["all"] / levels[x]["fixed"]["all"])) for x in low]
    assert f"cut delay by {min(cuts)} to {max(cuts)}% at every level up to full traffic" in text
    clear = [x for x in low if levels[x]["hi"] < 0]
    assert clear == [0.4, 0.5, 0.6, 0.7, 0.8] and levels[1]["lo"] < 0 < levels[1]["hi"]
    gains = [round(100 * (1 - levels[x]["ai"]["all"] / levels[x]["actuated"]["all"])) for x in clear]
    assert f"was {min(gains)} to {max(gains)}% lower than with sensors alone" in text
    steps = {x: float(r["ended_early"]) + float(r["held"]) for x, r in new.items()}
    assert round(1 / steps[0.4]) == round(1 / steps[0.5]) == 4
    assert f"one in {1 / steps[1]:.0f} at full traffic" in text
    assert steps[1.2] == steps[1.4] == 0                          # "the sensors run alone"

    def more(x, column):
        return round(float(new[x][column]) - float(sensors[x][column]))

    assert f"buses waited {more(0.7, 'bus_delay_s')} seconds longer than with sensors alone" in text
    north = "delay_boulevard_north_s"
    assert f"waited {more(0.7, north)} seconds longer at 70% and {more(0.8, north)} seconds" in text
    assert (f"waited {float(old[1]['bus_delay_s']):.0f} seconds instead of "
            f"{float(new[1]['bus_delay_s']):.0f}") in text


def test_short_answers_still_true():
    """The one-line answers beside the moving charts."""
    text, levels = words(), {r["x"]: r for r in build_platform.teamwork()}
    assert "it beat the timer. Sensors did better." in text         # numbers: the test above
    order = [average("all_delay_s", s) for s in ("fixed", "rl_corridor", "rl_one_junction", "actuated")]
    assert order == sorted(order, reverse=True)
    for x, r in levels.items():
        way = r["ways"]["all"]
        assert (way["d"], way["lo"], way["hi"]) == (r["d"], r["lo"], r["hi"])
        assert abs(way["from"] - r["actuated"]["all"]) < 0.06 and abs(way["to"] - r["ai"]["all"]) < 0.06
    bus, north = ({x: r["ways"][k] for x, r in levels.items()} for k in ("bus", "north"))
    assert bus[0.5]["hi"] < 0 < bus[0.7]["lo"]                      # "Mixed for buses"
    assert f"waited {bus[0.7]['d']:.0f} seconds longer at 70% traffic" in text
    assert north[0.8]["lo"] > 0 and f"paid for it: {north[0.8]['d']:.0f} seconds longer" in text
    others = [average("bus_delay_s", s) for s in ("fixed", "actuated", "rl_one_junction", "fixed_tuned")]
    assert average("bus_delay_s", "rl_corridor") < min(others)      # "quickest for buses"


def test_map_of_guesses_matches_the_inputs():
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    data = js("data/map.js")
    assert data == build_platform.roads(net)
    named = [r for r in data["roads"] if "name" in r]
    assert len(named) == 7 and sum(r["published"] for r in named) == 3
    assert "4 of 7" in PAGE and "3 of 7" in PAGE


def test_bus_section_still_true():
    text = words()
    timer, sensors, ai = (average("bus_delay_s", s) for s in ("fixed", "actuated", "rl_corridor"))
    assert f"fell from {timer} seconds with the ordinary timer to {ai}. Sensors reached {sensors}." in text
    halved = against("fixed", "rl_corridor", "bus_delay_s")[1]
    assert halved["pct"] < -50 and halved["hi"] < 0
    timer, sensors, ai = (average("all_delay_s", s) for s in ("fixed", "actuated", "rl_corridor"))
    assert (f"waited {ai} seconds, compared with {timer} with the ordinary timer "
            f"and {sensors} with sensors") in text
    low = [d for x, d in against("actuated", "rl_corridor", "bus_delay_s").items() if x <= 0.7]
    assert len(low) == 4 and all(d["lo"] > 0 for d in low)
    tuned, = rows("differences.csv", strategy="rl_corridor", compared_with="fixed_tuned",
                  metric="bus_delay_s", scale="1.0", bus_priority="0", compared_bus_priority="0")
    assert float(tuned["low_s"]) <= 0 <= float(tuned["high_s"])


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
