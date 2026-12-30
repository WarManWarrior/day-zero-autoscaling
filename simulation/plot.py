"""Draw tuning.json and held-out.json. python3 simulation/plot.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
LINES = [("on_rate", "HPA on request rate (ideal)", "#eb6834", 0.75), ("before_fix", "Ours before the fix", "#8a8984", 0.75),
         ("steady", "Ours after the fix", "#2a78d6", 0.85), ("steady_no_forecast", "Ours after the fix, no forecast", "#1baf7a", 0.85)]
rows = [r for f in ("tuning.json", "held-out.json") for r in json.loads((HERE / f).read_text())]
sets = list(dict.fromkeys(r["set"] for r in rows))
plt.rcParams.update({"font.size": 10, "text.color": "#0b0b0b", "axes.edgecolor": "#c3c2b7", "xtick.color": "#52514e", "ytick.color": "#52514e"})
fig, axes = plt.subplots(1, 4, figsize=(15, 4.6), layout="constrained")
for ax, name in zip(axes, sets):
    mine = [r for r in rows if r["set"] == name]
    base = next(r["cpu"] for r in mine if (r["arm"], r["fill"]) == ("on_rate", 0.75))
    ax.axvline(110, color="#c3c2b7", lw=1, ls="--")
    for arm, label, color, chosen in LINES:
        line = sorted((100 * r["cpu"] / base, r["late"], r["fill"]) for r in mine if r["arm"] == arm)
        ax.plot([x[0] for x in line], [x[1] for x in line], color=color, lw=2, label=label)
        dot = next(x for x in line if x[2] == chosen)
        ax.plot(*dot[:2], "o", ms=9, color=color, mec="#fcfcfb", mew=2)
    ax.set_title({"shop": "Shop's saved traffic", "made-up apps": "Made-up apps"}.get(name, name[0].upper() + name[1:]) + ("\n(settings chosen here)" if name in sets[:2] else "\n(held out)"),
                 loc="left", fontsize=11)
    ax.set_ylim(0)
    ax.set_xlabel("CPU set aside, % of the HPA on rate at 75%")
    ax.grid(color="#e1e0d9", lw=0.7)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("Seconds late, of 600")
fig.legend(*axes[0].get_legend_handles_labels(), loc="outside lower center", ncol=4, frameon=False)
fig.suptitle("SIMULATION: lower and further left is better. Dots are the settings compared; the dashed line is the 10% CPU limit", x=0.01, ha="left", fontsize=12)
for kind in ("png", "svg"):
    fig.savefig(HERE / f"cpu-against-late.{kind}", dpi=160, facecolor="#fcfcfb")
