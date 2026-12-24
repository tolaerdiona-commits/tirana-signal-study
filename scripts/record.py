"""Record a few minutes of one simulated run, for the platform's moving map."""
import xml.etree.ElementTree as ET

SEED = 1
BEGIN, LENGTH, EVERY = 2700, 240, 2     # 08:00 to 08:04, one position every 2 s
UNIT = 0.5                              # metres per position step


def name(strategy, bus_priority, scale):
    return f"{strategy}-{'bus' if bus_priority else 'nobus'}-{round(scale * 100)}"


def signal_lanes(net):
    """Lanes that end at a signal, in a fixed order."""
    lanes = {a.getID(): a for t in net.getTrafficLights() for a, _, _ in t.getConnections()}
    return [lanes[k] for k in sorted(lanes)]


def pack(numbers):
    """Small signed numbers to text: 0, -1, 1, -2... become consecutive characters."""
    return "".join(chr(35 + (2 * n if n >= 0 else -2 * n - 1)) for n in numbers)


def vehicles(fcd):
    """Per vehicle: first sample, first position, then the change at every sample."""
    tracks = {}
    count = 0
    for _, step in ET.iterparse(fcd):
        if step.tag != "timestep":
            continue
        t = float(step.get("time")) - BEGIN
        if t >= 0 and t % EVERY == 0:
            for v in step:
                spot = (round(float(v.get("x")) / UNIT), round(float(v.get("y")) / UNIT),
                        round(float(v.get("angle")) / 4) % 90)
                tracks.setdefault(v.get("id"), (count, v.get("type") == "bus", []))[2].append(spot)
            count += 1
        step.clear()
    out = []
    for first, bus, spots in tracks.values():
        moves = []
        px, py, _ = spots[0]
        for x, y, angle in spots:
            moves += [x - px, y - py, angle]
            px, py = x, y
        out.append([first, int(bus), spots[0][0], spots[0][1], pack(moves)])
    return out, count


def signals(net, path):
    """Colour of every signalled lane, stored whenever any of them changes."""
    order = {lane.getID(): i for i, lane in enumerate(signal_lanes(net))}
    links = {t.getID(): [(a.getID(), i) for a, _, i in t.getConnections()]
             for t in net.getTrafficLights()}
    now = ["r"] * len(order)
    changes = []
    by_time = {}
    for s in ET.parse(path).getroot().iter("tlsState"):
        by_time.setdefault(float(s.get("time")), []).append(s)
    for time, states in sorted(by_time.items()):
        if not BEGIN <= time < BEGIN + LENGTH:
            continue
        for s in states:
            seen = {}
            for lane, i in links[s.get("id")]:
                seen.setdefault(lane, set()).add(s.get("state")[i].lower())
            for lane, colours in seen.items():
                now[order[lane]] = next((c for c in "gy" if c in colours), "r")
        text = "".join(now)
        if not changes or changes[-1][1] != text:
            changes.append([int(time - BEGIN), text])
    return changes


def record(net, folder, strategy, bus_priority, scale):
    states = folder / "states.xml"
    extra_file = folder / "record.add.xml"
    extra_file.write_text("<additional>" + "".join(
        f'<timedEvent type="SaveTLSStates" source="{t.getID()}" dest="{states}"/>'
        for t in net.getTrafficLights()) + "</additional>")
    run(folder, strategy, bus_priority, scale, extra_file)
    tracks, samples = vehicles(folder / "fcd.xml")
    waiting = [int(s.get("waiting")) for s in ET.parse(folder / "summary.xml").getroot()
               if BEGIN <= float(s.get("time")) < BEGIN + LENGTH]
    return {"begin": BEGIN, "every": EVERY, "samples": samples, "unit": UNIT, "seed": SEED,
            "vehicles": tracks, "signals": signals(net, states), "outside": waiting[::EVERY]}


def run(folder, strategy, bus_priority, scale, extra_file):
    """TEMPORARY until scripts/simulate.py lands: the old fixed-time baseline."""
    import subprocess
    import make_demand
    import signals as plans
    from common import NET, binary
    if (strategy, bus_priority) != ("fixed", 0):
        raise SystemExit(f"no way to simulate {strategy} yet")
    make_demand.write(folder / "v.rou.xml", scale, SEED)
    make_demand.write_stops(folder / "stops.add.xml")
    plans.write(folder / "signals.add.xml")
    subprocess.run([binary("sumo"), "-n", str(NET), "-r", str(folder / "v.rou.xml"), "-a",
                    f"{folder}/stops.add.xml,{folder}/signals.add.xml,{extra_file}",
                    "--seed", str(SEED), "--end", str(BEGIN + LENGTH), "--step-length", "1",
                    "--time-to-teleport", "-1", "--collision.action", "warn",
                    "--fcd-output", str(folder / "fcd.xml"),
                    "--device.fcd.begin", str(BEGIN),
                    "--summary-output", str(folder / "summary.xml"),
                    "--no-step-log", "--no-warnings"], check=True)
