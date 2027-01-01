"""Draw stress-test.json, the simulated test in docs/STRESS_AND_CLUMPS.md, and the sign-in figures printed by clumps.py 4. python3 simulation/plot_stress.py"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from improve import HERE, mean

INK, SOFT, GREY, BLUE, GOLD, RED = "#0b0b0b", "#52514e", "#8a8984", "#2a78d6", "#b88700", "#c2452d"
out = {(r["world"], r["boot"], r["set"]): r["arms"] for r in json.loads((HERE / "stress-test.json").read_text())}
at = {a: ((c - 1) * 100, late) for a in next(iter(out.values())) for c, late in [mean(out, a)]}
SIGN_INS = [("No extra CPU", 5.3, 0), ("As in the practice runs:\nwaiting work cleared in 2 s", 2.7, 308), ("Cleared in 1 s", 0.8, 470), ("New: cleared in half the\ntime users accept", 0.2, 365), ("Cleared in a quarter of it", 0.0, 572)]

plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.edgecolor": "#c3c2b7", "xtick.color": SOFT, "ytick.color": INK, "axes.labelcolor": SOFT})
fig, (ax, bars) = plt.subplots(1, 2, figsize=(14, 6.6), width_ratios=[1.45, 1])
fig.subplots_adjust(left=0.055, right=0.975, top=0.80, bottom=0.17, wspace=0.42)
for start, name, color, mark in (("new x", "Ours, new: forecast from several guesses", BLUE, "o"), ("no forecast", "Ours without the forecast: a fixed spare share", GOLD, "s"),
                                 ("on_rate top-up", "Kubernetes by request rate with our extra CPU", GREY, "^"), ("stress x", "Ours, new, with live machine stress", RED, "D")):
    line = sorted(v for a, v in at.items() if a.startswith(start))
    ax.plot(*zip(*line), color=color, marker=mark, markersize=7, linewidth=2, markeredgecolor="white", label=name)
ax.plot(*at["new x2.5"], "o", color=BLUE, markersize=14, markeredgecolor=INK, label="Ours, new, at the setting chosen")
ax.plot(*at["before"], "X", color=INK, markersize=12, markeredgecolor="white", label="Ours as in the practice runs")
ax.plot(*at["perfect stress x2.5"], "D", color="white", markersize=8, markeredgecolor=RED, label="Live stress with a perfect reading")
ax.axvline(10, color=SOFT, linewidth=1, linestyle=(0, (4, 3)))
ax.text(10.4, 155, "CPU limit of our success rule", ha="left", va="top", color=SOFT, fontsize=9)
ax.set(xlabel="CPU compared with ordinary Kubernetes by request rate at 75% (%), which is late 162 s", ylabel="Time with late requests in ten minutes (s), mean of 30 cases", ylim=(0, 160))
ax.set_title("Less is better on both axes", loc="left", fontsize=11, color=SOFT)
ax.legend(frameon=False, fontsize=9, loc="lower left")
ax.grid(color="#eeede8")
ax.set_axisbelow(True)
for y, (name, poor, extra) in enumerate(SIGN_INS):
    bars.barh(y, poor, height=0.55, color=BLUE if name.startswith("New") else GREY)
    bars.text(poor + 0.1, y, f"{poor:.1f} s   ({extra} core-s extra)", va="center", fontsize=9.5)
bars.set(yticks=range(len(SIGN_INS)), yticklabels=[n for n, *_ in SIGN_INS], xlim=(0, 7.6), xlabel="Poor service for sign-ins in a ten-minute run (s)")
bars.invert_yaxis()
bars.set_title("Slow sign-ins: 8 practice runs on the shop, replayed\nIn brackets: extra CPU, all services", loc="left", fontsize=11, color=SOFT)
for a in (ax, bars):
    a.spines[["top", "right"]].set_visible(False)
fig.text(0.055, 0.945, "SIMULATION: a quicker boost helps sign-ins, the new forecast saves CPU, live machine stress doesn't help", fontsize=14, weight="bold")
fig.text(0.055, 0.895, "Left: made-up applications, 70 real app launches (Azure Functions 2019), pods that start in 5, 15 and 40 s, five kinds of machine slowdown. Right: requests logged on the 12-service shop.", fontsize=10, color=SOFT)
fig.text(0.055, 0.03, "Each point on a line is one setting. Not cluster results. Test and rules: docs/STRESS_AND_CLUMPS.md", fontsize=9, color=SOFT)
fig.savefig(HERE / "stress-test.png", dpi=150)
