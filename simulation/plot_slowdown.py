"""Draw slowdown-test.json, the simulated test in docs/SLOWDOWN.md. python3 simulation/plot_slowdown.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from simulate import RATES, WITH_OURS

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE / "slowdown-test.json").read_text())
at = {(r["world"], r["set"], r["arm"]): (r["cpu"], r["late"]) for r in rows}
worlds, sets = (list(dict.fromkeys(r[k] for r in rows)) for k in ("world", "set"))
TITLES = {"no slowdown": "Pods don't slow each other down", "own pods": "A service slows down with its own pods", "shared machine": "The whole machine slows down as it gets busy"}
BARS = [("Kubernetes by request rate, the better of two targets", "#8a8984"), ("Kubernetes with our launch pods and CPU top-up, at our CPU", "#c9a227"), ("Ours (seeded forecast)", "#2a78d6")]


def at_our_cpu(world, name):
    cpu = at[world, name, "ours"][0]
    line = sorted(v for (w, s, a), v in at.items() if (w, s) == (world, name) and a.partition(" at ")[0] == WITH_OURS)
    return next(l0 + (l1 - l0) * (cpu - c0) / (c1 - c0) for (c0, l0), (c1, l1) in zip(line, line[1:]) if c0 <= cpu <= c1)


plt.rcParams.update({"font.size": 10, "text.color": "#0b0b0b", "axes.edgecolor": "#c3c2b7", "xtick.color": "#52514e", "ytick.color": "#0b0b0b"})
fig, axes = plt.subplots(1, 3, figsize=(14, 6.8), sharey=True, sharex=True)
fig.subplots_adjust(left=0.095, right=0.99, top=0.81, bottom=0.13, wspace=0.05)
for ax, world in zip(axes, worlds):
    for y, name in enumerate(sets):
        best = min((at[world, name, a] for a in RATES), key=lambda v: v[1])
        ours = at[world, name, "ours"]
        for k, ((label, color), v) in enumerate(zip(BARS, (best[1], at_our_cpu(world, name), ours[1]))):
            where = y + 0.27 * (k - 1)
            ax.barh(where, v, 0.24, color=color, label=label if y == 0 else None)
            more = f"   CPU {ours[0] / best[0] - 1:+.0%}".replace("-", "\u2212") if k == 2 else ""
            ax.annotate(f"{v:.0f}{more}", (v, where), (4, 0), textcoords="offset points", va="center", fontsize=9, color="#0b0b0b")
    ax.set_title(TITLES[world], fontsize=11, loc="left")
    ax.set_xlabel("Seconds of late work, of 600")
    ax.grid(axis="x", color="#e1e0d9", lw=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_xlim(0, 300)
axes[0].set_yticks(range(len(sets)), [s.replace(", pods", ",\npods") for s in sets])
axes[0].invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.005, 0.94), ncols=3, frameon=False)
fig.text(0.01, 0.95, "Less work per pod, 80% of expected users: third simulated test", ha="left", va="bottom", fontsize=13, fontweight="bold")
fig.supxlabel("SIMULATION, NOT A RESULT. Applications: made-up ones, up to 600 users who wait for replies, real Azure traffic patterns that nothing was tuned on. Shorter bars are better.\n"
              "CPU: ours compared with the grey bar. The rule allows at most +10%.", fontsize=8, color="#52514e")
for kind in ("png", "svg"):
    fig.savefig(HERE / f"slowdown-test.{kind}", dpi=180, facecolor="#fcfcfb")
