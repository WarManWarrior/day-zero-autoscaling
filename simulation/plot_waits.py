"""The graph of the final simulated test in docs/NEW_IDEAS.md, from waits-test.json. SIMULATION.   python3 simulation/plot_waits.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
LINES = {"new": ("Ours, without the CPU boost", "#2a78d6", "o-"), "no forecast": ("Ours without its forecast", "#1baf7a", "s-"),
         "rate": ("Kubernetes by request rate", "#eb6834", "^-"), "cpu": ("Kubernetes by CPU", "#777777", "D-")}
found = json.loads((HERE / "waits-test.json").read_text())
fig, axes = plt.subplots(2, 2, figsize=(11, 8))
for ax, name in zip(axes.flat, ["shop", *(f"made-up applications, start-up {b} s" for b in (5, 15, 40))]):
    mean = found[name]["mean"]
    for key, (label, colour, style) in LINES.items():
        points = sorted(v for k, v in mean.items() if k.rsplit(" ", 1)[0] == key)
        ax.plot([x for x, _ in points], [y for _, y in points], style, color=colour, label=label, lw=2, ms=6)
    cpu, late = mean["no user number 1.2"]
    ax.plot(cpu, late, "*", color="#2a78d6", ms=15, mec="white", label="Ours, not told how many users to expect")
    ax.set_title({"shop": "12-service shop, pods start in 13 to 14 s"}.get(name, name[0].upper() + name[1:]), fontsize=11, loc="left")
    ax.set(ylim=0, xlabel="CPU set aside (core-seconds in 10 minutes)", ylabel="Poor service (s of 600)")
    ax.grid(color="#e6e6e6")
    ax.spines[["top", "right"]].set_visible(False)
fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False)
fig.suptitle("SIMULATION, not a result: poor service against CPU on 70 launches nothing had used (Azure Functions 2019)\n"
             "Each line joins one autoscaler's settings. Lower and further left is better", fontsize=12)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(HERE / "waits-test.png", dpi=150)
