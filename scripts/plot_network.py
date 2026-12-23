"""Draw the corridor network to network/corridor.png."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sumolib

from common import NET, ROOT

LABELS = {"J1_boulevard": "J1 Boulevard", "J2_church": "J2 Church bridge",
          "J3_elbasan": "J3 Elbasan Street"}


def main():
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    fig, ax = plt.subplots(figsize=(11, 8))
    for edge in net.getEdges():
        for lane in edge.getLanes():
            bus_only = not lane.allows("passenger")
            ax.plot(*zip(*lane.getShape()), lw=2, color="#d1495b" if bus_only else "#6b7280",
                    zorder=2 if bus_only else 1)
    for tls in net.getTrafficLights():
        points = [c[0].getShape()[-1] for c in tls.getConnections()]
        x, y = (sum(p[i] for p in points) / len(points) for i in (0, 1))
        ax.annotate(LABELS[tls.getID()], (x, y), xytext=(x - 110, y + 95), fontsize=12,
                    weight="bold", arrowprops={"arrowstyle": "->"})
    ax.plot([], [], color="#6b7280", lw=2, label="General traffic lane")
    ax.plot([], [], color="#d1495b", lw=2, label="Bus lane (from OpenStreetMap)")
    ax.legend(loc="lower right", frameon=False)
    ax.set_aspect("equal")
    ax.set_xlabel("metres")
    ax.set_ylabel("metres")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Modelled corridor. Road data © OpenStreetMap contributors", loc="left")
    fig.tight_layout()
    fig.savefig(ROOT / "network" / "corridor.png", dpi=110)


if __name__ == "__main__":
    main()
