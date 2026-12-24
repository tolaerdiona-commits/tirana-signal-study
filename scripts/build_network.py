"""Build the corridor network from the stored OpenStreetMap extract.

1. keep only the listed OSM ways, 2. let netconvert make SUMO "plain" files,
3. join each junction's two halves (either side of the Lana) under one signal
controller, 4. build the final network.
"""
import gzip
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from common import NET, ROOT, SUMO_HOME, binary

RAW = ROOT / "data" / "raw" / "osm_area_2026-12-23.osm.xml.gz"

WAYS = {
    "Bajram Curri (eastbound)": """458516470 469955589 469955590 469779164 514142310
        554135070 245454176 676254470 256333136 256328726 1056181378 554135063 245454178""",
    "Zhan d'Ark / Gjergj Fishta (westbound)": """514198843 514198842 459034631 245454183
        459034630 295121379 676919281 459034660 735271877 245454181 469773337 458516472""",
    "Elbasan junction bridges": "229347187 295121391 469432609 229347217 295121388 295121389",
    "George W. Bush": "229347201 727918248",
    "Elbasan Street": """458516460 229347191 1056181377 458516465 458516467 256334739
        458516464 458516463 672291930 256334740 207187323 1055898917""",
    "Deshmoret e Kombit": """458516557 733048023 469773338 458516595 458516589 1198776209
        458516562 1198776207 37233844 1198776210 469773340 458516604 458516601 37233867
        676477787""",
    "Papa Gjon Pali II": "554135069 4042272",
}
KEEP = {w for ids in WAYS.values() for w in ids.split()}

# Signalised node -> controller. OSM signal nodes identify each node after joining.
CONTROLLERS = {
    "4545057820": "J1_boulevard",   # south half (Bajram Curri)
    "3871017209": "J1_boulevard",   # north half (Zhan d'Ark)
    "4545057861": "J2_church",      # Bajram Curri / Papa Gjon Pali II
    "15492718": "J2_church",        # pedestrian signal on Zhan d'Ark
    "12979170344": "J3_elbasan",    # south half (Bajram Curri)
    "4549559471": "J3_elbasan",     # north half (Zhan d'Ark)
}


def filter_osm(target):
    with gzip.open(RAW) as f:
        root = ET.parse(f).getroot()
    ways = [w for w in root.iter("way") if w.get("id") in KEEP]
    missing = KEEP - {w.get("id") for w in ways}
    if missing:
        raise SystemExit(f"ways missing from the OSM extract: {missing}")
    used = {nd.get("ref") for w in ways for nd in w.iter("nd")}
    for child in list(root):
        if child.tag == "way" and child.get("id") not in KEEP:
            root.remove(child)
        elif child.tag == "node" and child.get("id") not in used:
            root.remove(child)
        elif child.tag == "relation":
            tags = {t.get("k"): t.get("v") for t in child.iter("tag")}
            if tags.get("type") != "restriction":
                root.remove(child)
    ET.ElementTree(root).write(target)


def assign_controllers(prefix):
    path = Path(f"{prefix}.nod.xml")
    tree = ET.parse(path)
    found = set()
    for node in tree.getroot().iter("node"):
        node.set("type", "priority")
        for k in ("tl", "tlType", "tlLayout"):
            node.attrib.pop(k, None)
        key = NODE_OF.get(node.get("id"))
        if key:
            node.set("type", "traffic_light")
            node.set("tl", CONTROLLERS[key])
            found.add(key)
    if found != set(CONTROLLERS):
        raise SystemExit(f"signals not placed: {set(CONTROLLERS) - found}")
    tree.write(path)


NODE_OF = {}

# Lane links netconvert got wrong when merging OSM's short edges, rebuilt by hand from the
# OSM lane tags: from edge -> [(from lane, to edge, to lane)]. Lane 0 is the rightmost.
# Two links of one approach never cross or merge inside a junction, because crossing
# streams with the same green can lock the junction for good. To confirm on site.
BUS = "bus"  # link for buses only
CONNECTIONS = {
    # 4 lanes narrow to 3; keep the bus lane continuous
    "458516470#1": [(0, "469955589#0", 0), (1, "469955589#0", 1), (2, "469955589#0", 2),
                    (3, "469955589#0", 2)],
    "469955589#0": [(0, "469779164#2", 0, BUS), (0, "37233867#1", 0), (1, "469779164#2", 1),
                    (2, "469779164#2", 2), (2, "469773338", 2), (2, "469773338", 3)],
    "733048023#0": [(0, "469773338", 0, BUS), (0, "469779164#2", 1), (1, "469773338", 1),
                  (2, "469773338", 2), (3, "469773338", 3)],
    "469773338": [(0, "458516562#1", 0), (1, "458516562#1", 1), (2, "458516562#1", 2),
                  (3, "458516472#1", 1)],
    "245454181#0": [(0, "458516472#1", 0, BUS), (0, "458516562#1", 0), (1, "458516472#1", 1),
                    (2, "458516472#1", 2), (2, "469773340", 1), (2, "469773340", 2)],
    # cars must not be led into the bus lane
    "-4042272": [(0, "245454176", 1), (1, "245454176", 2)],
    # 3 car lanes face 2 beyond the junction; the leftmost is left unused
    "554135070#0": [(0, "245454176", 0, BUS), (0, "-554135069", 0), (1, "245454176", 1),
                    (2, "245454176", 2)],
    "676254470": [(0, "256333136#0", 0, BUS), (0, "458516463", 0), (1, "256333136#0", 1),
                  (2, "256333136#0", 2), (3, "256333136#0", 3)],
    # left turn onto the bridge from the left lane, not from the bus lane
    "256333136#0": [(0, "554135063", 0), (1, "554135063", 1), (2, "554135063", 2),
                    (3, "229347217", 1), (3, "229347217", 2)],
    "514198842": [(0, "295121379", 0, BUS), (0, "727918248#1", 0), (1, "295121379", 1),
                  (2, "295121379", 2), (3, "229347187", 1), (3, "229347187", 2)],
    "256334739": [(0, "554135063", 0), (0, "229347217", 0), (1, "229347217", 1),
                  (1, "229347217", 2)],
}
# On the last stretch before these stop lines, cars turning right share the bus lane.
RIGHT_TURNS_SHARE_BUS_LANE = {"469955589#0", "733048023#0", "514198842", "554135070#0",
                              "676254470"}


def fix_lane_access(prefix):
    """OSM's psv:lanes tags ban buses from Boulevard car lanes, which strands them where
    the bus lane ends. Let buses use every car lane; bus lanes stay closed to cars."""
    path = Path(f"{prefix}.edg.xml")
    tree = ET.parse(path)
    root = tree.getroot()
    for lane in [*root.iter("edge"), *root.iter("lane")]:
        banned = lane.get("disallow", "").split()
        if "bus" in banned and "passenger" not in banned:
            lane.set("disallow", " ".join(c for c in banned if c != "bus"))
        allowed = lane.get("allow", "").split()
        if "passenger" in allowed and "bus" not in allowed:
            lane.set("allow", " ".join([*allowed, "bus"]))
    for edge in root.iter("edge"):
        if edge.get("id") in RIGHT_TURNS_SHARE_BUS_LANE:
            lane = next(x for x in edge.iter("lane") if x.get("index") == "0")
            lane.set("allow", "bus taxi passenger")
            lane.attrib.pop("disallow", None)
    tree.write(path)


def fix_connections(prefix):
    path = Path(f"{prefix}.con.xml")
    tree = ET.parse(path)
    root = tree.getroot()
    for child in list(root):
        if child.tag != "connection" or child.get("from") in CONNECTIONS:
            root.remove(child)
    for source, links in CONNECTIONS.items():
        for lane, target, target_lane, *only in links:
            ET.SubElement(root, "connection", {
                "from": source, "to": target,
                "fromLane": str(lane), "toLane": str(target_lane),
                **({"allow": only[0]} if only else {})})
    tree.write(path)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        osm, plain = f"{tmp}/c.osm.xml", f"{tmp}/plain"
        filter_osm(osm)
        subprocess.run([
            binary("netconvert"), "--osm-files", osm,
            "-t", str(SUMO_HOME / "data/typemap/osmNetconvert.typ.xml"),
            "--osm.lane-access", "--osm.turn-lanes", "--geometry.remove",
            "--geometry.remove.keep-edges.explicit", "733048023#0",
            "--junctions.join", "--junctions.join-dist", "10",
            "--tls.guess-signals", "--tls.guess-signals.dist", "25",
            "--no-turnarounds", "--output.street-names", "--output.original-names",
            "--no-warnings", "-o", f"{tmp}/first.net.xml", "--plain-output-prefix", plain,
        ], check=True)
        locate_nodes(osm, f"{tmp}/first.net.xml")
        assign_controllers(plain)
        fix_lane_access(plain)
        fix_connections(plain)
        subprocess.run([
            binary("netconvert"), "--node-files", f"{plain}.nod.xml",
            "--edge-files", f"{plain}.edg.xml", "--connection-files", f"{plain}.con.xml",
            "--type-files", f"{plain}.typ.xml",
            "--no-turnarounds", "--output.street-names", "--no-warnings",
            "--tls.default-type", "static", "-o", str(NET),
        ], check=True)
    print(f"wrote {NET}")


def locate_nodes(osm, net_file):
    """Find which network node each signal in CONTROLLERS belongs to (nearest node)."""
    import sumolib
    net = sumolib.net.readNet(net_file)
    pos = {n.get("id"): (float(n.get("lon")), float(n.get("lat")))
           for n in ET.parse(osm).getroot().iter("node")}
    for osm_id in CONTROLLERS:
        x, y = net.convertLonLat2XY(*pos[osm_id])
        best = min((n for n in net.getNodes() if len(n.getIncoming()) and len(n.getOutgoing())),
                   key=lambda n: (n.getCoord()[0] - x) ** 2 + (n.getCoord()[1] - y) ** 2)
        NODE_OF[best.getID()] = osm_id


if __name__ == "__main__":
    main()
