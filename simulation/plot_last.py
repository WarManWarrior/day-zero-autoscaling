"""Draw last-test.json, the simulated test of the elastic method, or final-test.json, of the seeded one. python3 simulation/plot_last.py [final]"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
BARS = [("on_rate", 0.75, "Kubernetes by request rate (ideal version)", "#8a8984"), ("elastic", 0.5, "Ours: plan, weights, forecast and CPU top-up", "#2a78d6"),
        ("elastic, 30% too few users expected", 0.5, "Ours, with 30% too few users expected", "#eb6834")]
NAME, TITLE = "last-test", "More CPU for running pods during a rush: last simulated test"
if sys.argv[1:] == ["final"]:
    NAME, TITLE = "final-test", "One forecast, seeded before launch: second simulated test"
    BARS = [BARS[0], ("on_rate with launch pods and top-up", 0.85, "Kubernetes with our launch pods and the CPU top-up, at 85%", "#c9a227"),
            ("helped", 2.2, "Ours: seeded forecast, with the CPU top-up", "#2a78d6"), ("30% too few users expected", 2.2, "Ours, with 30% too few users expected", "#eb6834")]
HIGH = 0.84 / len(BARS)
rows = {(r["set"], r["arm"], r["setting"]): r for r in json.loads((HERE / f"{NAME}.json").read_text())}
sets = list(dict.fromkeys(k[0] for k in rows))
plt.rcParams.update({"font.size": 10, "text.color": "#0b0b0b", "axes.edgecolor": "#c3c2b7", "xtick.color": "#52514e", "ytick.color": "#0b0b0b"})
fig, axes = plt.subplots(1, 2, figsize=(12, 6.6), sharey=True)
fig.subplots_adjust(left=0.11, right=0.985, top=0.87 if len(BARS) == 3 else 0.85, bottom=0.13, wspace=0.04)
for ax, key, title in zip(axes, ("late", "cpu"), ("Seconds of late work, of 600", "CPU set aside, % of Kubernetes by request rate")):
    for y, name in enumerate(sets):
        for k, (arm, setting, label, color) in enumerate(BARS):
            v = rows[name, arm, setting][key] * (100 / rows[name, "on_rate", 0.75]["cpu"] if key == "cpu" else 1)
            at = y + HIGH * (k - (len(BARS) - 1) / 2)
            ax.barh(at, v, 0.9 * HIGH, color=color, label=label if y == 0 else None)
            ax.annotate(f"{v:.0f}", (v, at), (-4, 0), textcoords="offset points", va="center", ha="right", fontsize=9 if len(BARS) == 3 else 8, color="white", fontweight="bold")
    ax.set_xlabel(title)
    ax.grid(axis="x", color="#e1e0d9", lw=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
axes[1].axvline(110, color="#52514e", lw=1, ls="--")
axes[1].annotate("limit: 110", (110, -0.62), (4, 0), textcoords="offset points", fontsize=9, color="#52514e", va="center")
axes[1].set_xlim(0, 135)
axes[0].set_yticks(range(len(sets)), [s.replace(", pods", ",\npods") for s in sets])
axes[0].invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.005, 0.945), ncols=3 if len(BARS) == 3 else 2, frameon=False)
fig.text(0.01, 0.955, TITLE, ha="left", va="bottom", fontsize=13, fontweight="bold")
fig.supxlabel("SIMULATION, NOT A RESULT. Applications: made-up ones, up to 600 users, real Azure call counts every 5 s that nothing was tuned on. Shorter bars are better.",
              fontsize=8, color="#52514e")
for kind in ("png", "svg"):
    fig.savefig(HERE / f"{NAME}.{kind}", dpi=180, facecolor="#fcfcfb")
