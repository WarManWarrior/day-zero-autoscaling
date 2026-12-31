"""Draw plan.json, the last simulated test of the launch plan. python3 simulation/plot_plan.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
BARS = [("on_rate", 0.75, "Kubernetes by request rate (ideal version)", "#8a8984"), ("planned", 1.0, "Ours, launch plan", "#2a78d6")]
rows = json.loads((HERE / "plan.json").read_text())
sets = list(dict.fromkeys(r["set"] for r in rows))
plt.rcParams.update({"font.size": 10, "text.color": "#0b0b0b", "axes.edgecolor": "#c3c2b7", "xtick.color": "#52514e", "ytick.color": "#0b0b0b"})
fig, axes = plt.subplots(1, 2, figsize=(12, 5.4), sharey=True, layout="constrained")
for ax, key, title in zip(axes, ("late", "cpu"), ("Seconds of late work, of 600", "CPU set aside, % of Kubernetes by request rate")):
    for y, name in enumerate(sets):
        base = next(r["cpu"] for r in rows if (r["set"], r["arm"], r["fill"]) == (name, "on_rate", 0.75))
        for k, (arm, fill, label, color) in enumerate(BARS):
            v = next(r[key] for r in rows if (r["set"], r["arm"], r["fill"]) == (name, arm, fill))
            v = 100 * v / base if key == "cpu" else v
            ax.barh(y + 0.38 * k - 0.19, v, 0.34, color=color, label=label if y == 0 else None)
            ax.annotate(f"{v:.0f}", (v, y + 0.38 * k - 0.19), (-5, 0), textcoords="offset points", va="center", ha="right", fontsize=9, color="white", fontweight="bold")
    ax.set_xlabel(title)
    ax.grid(axis="x", color="#e1e0d9", lw=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
axes[1].axvline(110, color="#52514e", lw=1, ls="--")
axes[1].annotate("limit: 110", (110, -0.62), (4, 0), textcoords="offset points", fontsize=9, color="#52514e", va="center")
axes[1].set_xlim(0, 135)
axes[0].set_yticks(range(len(sets)), [s.replace(", pods", ",\npods") for s in sets])
axes[0].invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2, frameon=False)
fig.suptitle("Launch plan: last simulated test", x=0.01, ha="left", fontsize=13, fontweight="bold")
fig.supxlabel("SIMULATION, NOT A RESULT. Applications: made-up ones, up to 600 users, real Azure call counts every 5 s that nobody had tuned on. Shorter bars are better.",
              fontsize=8, color="#52514e")
for kind in ("png", "svg"):
    fig.savefig(HERE / f"plan.{kind}", dpi=180, facecolor="#fcfcfb")
