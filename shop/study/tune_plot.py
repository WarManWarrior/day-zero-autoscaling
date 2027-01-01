"""Graphs of the trial runs (docs/TRIALS.md). Needs matplotlib.

  python3 tune_plot.py              the shop's tuning trials, and Train Ticket's memory check if there is one
Writes to pilot/results/shop-tuning-trials/ and pilot/results/train-ticket-check/. Every graph names its application and says "trial runs, not results".
"""
import csv
import json
import statistics as st
from pathlib import Path

import tune
from tune import ADDED, GRID, PLAN, MAX_CPU, PATTERNS, REFERENCE, study

import plot  # the pilot's colours and style  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

OUT, TICKETS = study.KIT / "results/shop-tuning-trials", study.KIT / "results/train-ticket-check"
NAMES = {"steady": "Ours, CPU fix", "steady_reactive": "Ours, CPU fix,\nno forecast", "hpa_rate": "Kubernetes, request rate", "hpa_cpu": "Kubernetes, CPU",
         "prophet": "Prophet", "relief": "Ours, corrected", "relief_reactive": "Ours, corrected,\nno forecast", "ours": "Ours before the CPU fix",
         "planned": "Ours, launch plan", "hpa_rate_plan": "Kubernetes, request rate,\nwith our launch plan",
         "elastic": "Ours, CPU top-up", "seeded": "Ours, seeded forecast", "hpa_rate_topup": "Kubernetes, request rate,\nwith our launch pods and top-up"}
SHOP = "Application: e-commerce shop (12 services), up to 600 users, Azure traffic patterns 6 and 7, first launch.  TRIAL RUNS, NOT RESULTS"
POOR, CPU = f"Seconds of poor service, of {study.WINDOW}", "CPU set aside (core-seconds)"
MARKS = "o", "D"


def tried(found):
    """The first plan's autoscalers, and the added ones once they have runs."""
    return [a for a in {**PLAN, **ADDED} if any(k[0] == a for k in found)] + list(GRID)


def settings(found, ideal):
    """Every setting of every autoscaler: time against CPU."""
    arms = tried(found)
    fig, axes = plt.subplots(1, len(arms), figsize=(2.8 * len(arms), 3.9), sharex=True, sharey=True, layout="constrained")
    for ax, arm in zip(axes, arms):
        chosen = tune.choose(found, arm)
        mean = sorted((v, st.mean(r[1] for r in by.values()), st.mean(r[0] for r in by.values()))
                      for (a, v), by in found.items() if a == arm and set(by) == set(PATTERNS))
        ax.axvline(MAX_CPU * ideal, color=plot.ORANGE, linewidth=1.5, linestyle="--", label=f"Tuning limit: {MAX_CPU} x ideal CPU")
        ax.plot([m[1] for m in mean], [m[2] for m in mean], color=plot.BLUE, linewidth=2, marker="o", markersize=7, label="Setting tried (mean of 2 patterns)")
        for v, c, p in mean:
            if v == chosen:
                ax.plot(c, p, "o", markersize=14, markerfacecolor="none", markeredgecolor=plot.INK, markeredgewidth=1.5, label="Chosen by the rule")
            ax.annotate(f"{v:.0%}", (c, p), xytext=(0, 11), textcoords="offset points", ha="center", color=plot.INK)
        ax.set_title(NAMES[arm], fontweight="bold")
        ax.set_xlabel(CPU)
    axes[0].set_ylabel(POOR)
    top = axes[0].get_ylim()[1]
    axes[0].set_ylim(-0.04 * top, 1.1 * top)
    seen = {label: h for ax in axes for h, label in zip(*ax.get_legend_handles_labels())}
    fig.legend(seen.values(), seen.keys(), loc="outside upper right", ncols=3)
    fig.supxlabel(SHOP + "\nPercentages: share of a pod each autoscaler tries to fill. Lower left is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "settings", "Shop: what each setting costs and gives", "")


def compared(found):
    """Our method before the fix, after it, and every competitor at its chosen setting."""
    rows = [("ours", REFERENCE[1])] + [(a, v) for a in tried(found) if (v := tune.choose(found, a))]
    rows = [r for r in rows if set(found.get(r, {})) == set(PATTERNS)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU + ", all services")):
        ax, top = axes[i], max(r[i] for k in rows for r in found[k].values()) or 1
        for y, key in enumerate(reversed(rows)):
            mean, shade = st.mean(r[i] for r in found[key].values()), plot.BLUE if key[0].startswith(("ours", "steady", "relief", "planned", "elastic", "seeded")) else plot.OTHER
            ax.plot([mean, mean], [y - 0.3, y + 0.3], color=plot.INK, linewidth=2, label="Mean" if y == 0 else None)
            for p, mark in zip(PATTERNS, MARKS):
                ax.plot(found[key][p][i], y, mark, color=shade, markersize=8, markeredgecolor="white", label=f"Pattern {p}" if y == 0 else None)
            ax.annotate(f"{mean:,.0f}", (1, y), xycoords=("axes fraction", "data"), ha="right", va="center", color=plot.INK)
        ax.set_xlim(-0.02 * top, 1.16 * top)
        ax.set_xlabel(label)
    axes[0].set_yticks(range(len(rows)), [f"{NAMES[a]} ({v:.0%})" for a, v in reversed(rows)], color=plot.INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=3)
    fig.supxlabel(SHOP + "\nIn brackets: the setting used. Two runs each can't show a winner. Numbers at the right: means. Lower is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "compared", "Shop: every autoscaler at its chosen setting", "")


def forecast(found):
    """With and without the forecast, everything else the same."""
    pairs = [(m, v, p) for m in ("relief", "steady") for v in sorted(v for a, v in found if a == m) for p in PATTERNS
             if p in found[m, v] and p in found.get((m + "_reactive", v), {})]
    fig, axes = plt.subplots(1, 2, figsize=(11, 1.4 + 0.28 * len(pairs)), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU + ", all services")):
        for y, (m, v, p) in enumerate(reversed(pairs)):
            a, b = found[m + "_reactive", v][p][i], found[m, v][p][i]
            axes[i].plot([a, b], [y, y], color=plot.GRID, linewidth=3, zorder=1)
            axes[i].plot(a, y, "o", color=plot.OTHER, markersize=9, label="Without the forecast" if y == 0 else None)
            axes[i].plot(b, y, "D", color=plot.BLUE, markersize=7, label="With the forecast" if y == 0 else None)
        axes[i].set_xlabel(label)
        axes[i].margins(x=0.08)
    axes[0].set_yticks(range(len(pairs)), [f"{NAMES[m]}, {v:.0%}, pattern {p}" for m, v, p in reversed(pairs)], color=plot.INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2)
    fig.supxlabel(SHOP + "\nMethod: ours, before and after its correction, at each setting. One run each, so small differences may be chance. Further left is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "forecast", "Shop: does the forecast help?", "")


def repeats(found, again):
    """The same run done twice: how far apart do two runs land?"""
    jobs = [(k, p) for k in sorted(again, key=str) for p in sorted(again[k])]
    fig, axes = plt.subplots(1, 2, figsize=(11, 1.9 + 0.45 * len(jobs)), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU + ", all services")):
        for y, (k, p) in enumerate(jobs):
            a, b = found[k][p][i], again[k][p][i]
            axes[i].plot([a, b], [y, y], color=plot.GRID, linewidth=3, zorder=1)
            axes[i].plot(a, y, "o", color=plot.OTHER, markersize=9, label="First run" if y == 0 else None)
            axes[i].plot(b, y, "D", color=plot.BLUE, markersize=7, label="Repeat" if y == 0 else None)
            for x, other in ((a, b), (b, a)):
                axes[i].annotate(f"{x:,.0f}", (x, y), (8 if x > other else -8, 0), textcoords="offset points", va="center", ha="left" if x > other else "right",
                                 fontsize=9, color=plot.INK)
        axes[i].set_xlabel(label)
        axes[i].margins(x=0.15, y=0.25)
        axes[i].set_xlim(left=min(0, axes[i].get_xlim()[0]))
    axes[0].set_yticks(range(len(jobs)), [NAMES[a].replace("\n", " ") + f", {v:.0%}, pattern {p}" for (a, v), p in jobs], color=plot.INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=2)
    fig.supxlabel(SHOP + "\nSame autoscaler, setting, traffic and users, run twice. The laptop was disturbed during the first runs and quiet during the repeats.",
                  fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "repeats", "Shop: the same run, done twice", "")


def over_time(found):
    rows = [("ours", REFERENCE[1])] + [(a, v) for a in tried(found) if (v := tune.choose(found, a))]
    fig, axes = plt.subplots(len(rows) + 1, len(PATTERNS), figsize=(11, 1.6 * len(rows) + 2.4), sharex=True, sharey="row", squeeze=False, layout="constrained")
    most = 0
    for col, p in enumerate(PATTERNS):
        for ax, (a, v) in zip(axes[1:, col], rows):
            run = tune.folder((a, v, p))
            if not (run / "done").exists():
                continue
            began, bad = float((run / "start.txt").read_text()), study.poor_seconds(run)
            series = [(float(r["epoch"]) - began, sum(int(r[f"{s}_ready"]) for s in study.manifests.SERVICES)) for r in csv.DictReader((run / "pods.csv").open())]
            series = [r for r in series if 0 <= r[0] < study.WINDOW]
            for b, poor in enumerate(bad):
                if poor:
                    ax.axvspan(b * study.BIN, (b + 1) * study.BIN, color=plot.SHORT, linewidth=0, label="Poor service")
            ax.step(*zip(*series), where="post", color=plot.BLUE, linewidth=2, label="Pods ready, all services")
            most = max(most, *(n for _, n in series))
            ax.set_title(f"{NAMES[a].replace(chr(10), ' ')} ({v:.0%}): {study.BIN * sum(bad)} s poor", color=plot.INK)
            ax.set_ylabel("Pods")
        knots = json.loads((study.HERE / f"patterns/launch-{p}.json").read_text())["knots"]
        axes[0][col].plot([t for t, _ in knots], [study.USERS * r / max(x for _, x in knots) for _, r in knots], color=plot.SOFT, linewidth=1.5)
        axes[0][col].set_title(f"Traffic: Azure pattern {p}", fontweight="bold")
        axes[-1][col].set_xlabel("Seconds after launch")
    axes[0][0].set_ylabel("Users")
    for ax in axes[1:].flat:
        ax.set_ylim(0, 1.05 * most)
    seen = {label: h for ax in axes.flat for h, label in zip(*ax.get_legend_handles_labels())}
    fig.legend(seen.values(), seen.keys(), loc="outside upper right", ncols=2)
    fig.supxlabel(SHOP, fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "over-time", "Shop: pods over time at the chosen settings", "")


def tickets(folder):
    """Memory and copies while 600 passengers use Train Ticket."""
    mixes = sorted(p.parent for p in folder.glob("*/found.json"))
    fig, axes = plt.subplots(2, len(mixes), figsize=(5.5 * len(mixes), 5.6), sharex=True, sharey="row", squeeze=False, layout="constrained")
    most = 0
    for col, mix in enumerate(mixes):
        rows = [json.loads(x) for x in (mix / "watch.jsonl").read_text().splitlines()]
        t = [(r["time"] - rows[0]["time"]) / 60 for r in rows]
        top, low = axes[0][col], axes[1][col]
        top.plot(t, [r["memory"][0] / 1024 for r in rows], color=plot.BLUE, linewidth=2, label="In use")
        top.axhline(sum(rows[0]["memory"]) / 1024, color=plot.ORANGE, linewidth=1.5, linestyle="--", label="All that Docker has")
        top.set_ylim(bottom=0)
        top.set_title(f"Mix of actions: {mix.name}", fontweight="bold")
        low.step(t, [sum(n for s, n in r["pods"][0].items() if s.startswith("ts-")) for r in rows], where="post", color=plot.BLUE, linewidth=2)
        low.axhline(28, color=plot.SOFT, linewidth=1, linestyle=":", label="One copy of each service (28)")
        most = max(most, *(sum(n for s, n in r["pods"][0].items() if s.startswith("ts-")) for r in rows))
        low.set_ylim(0, 1.15 * most)
        low.set_xlabel("Minutes")
    axes[0][0].set_ylabel("Memory (GB)")
    axes[1][0].set_ylabel("Copies ready, all services")
    for ax in axes[:, 0]:
        ax.legend(loc="lower right")
    fig.supxlabel("Application: Train Ticket (28 services), up to 600 passengers, Azure traffic pattern 6. Method: ours after the CPU fix.\n"
                  "A CHECK, NOT A RESULT: no other autoscaler was tried.", fontsize=8, color=plot.SOFT)
    plot.save(fig, TICKETS, "memory-and-copies", "Train Ticket: does it fit in the laptop's memory?", "")


def practice():
    """The practice runs of docs/PRACTICE_RUNS.md: every run, with the best earlier competitor for comparison."""
    both = [tune.scores(d) for d in tune.PLAN_ROUNDS]
    rows = [(k, [(p, b[k][p]) for b in both for p in sorted(b.get(k, {}))]) for k in (("seeded", 2.0), ("hpa_rate_topup", 0.85), ("hpa_rate", 0.85))]
    rows.append((("prophet", 0.5), sorted(tune.scores()["prophet", 0.5].items())))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU + ", all services")):
        ax = axes[i]
        for y, ((arm, v), runs) in enumerate(reversed(rows)):
            mean, shade = st.mean(r[i] for _, r in runs), plot.BLUE if arm == "seeded" else plot.OTHER
            ax.plot([mean, mean], [y - 0.3, y + 0.3], color=plot.INK, linewidth=2, label="Mean" if y == 0 else None)
            for n, (p, r) in enumerate(runs):               # a little apart, because some runs are equal
                ax.plot(r[i], y + 0.16 * (n - (len(runs) - 1) / 2), MARKS[PATTERNS.index(p)], color=shade, markersize=8, markeredgecolor="white",
                        label=f"Pattern {p}" if y == 0 else None)
            ax.annotate(f"{mean:,.0f}", (1, y), xycoords=("axes fraction", "data"), ha="right", va="center", color=plot.INK)
        ax.set_xlim(0, 1.16 * max(r[i] for _, runs in rows for _, r in runs))
        ax.set_xlabel(label)
    names = {"seeded": "Ours, seeded forecast", "prophet": "Prophet (50%), only two runs,\nfrom the night before"}
    axes[0].set_yticks(range(len(rows)), [names.get(a, f"{NAMES[a]} (85%)") for (a, _), _ in reversed(rows)], color=plot.INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=3)
    fig.supxlabel(SHOP.replace("TRIAL RUNS", "PRACTICE RUNS") + "\nEach mark is one run of ten minutes. Numbers at the right: means. Lower is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, study.KIT / "results/shop-practice-runs", "practice", "Shop: the newest method in 12 practice runs, 31 December 2026", "")


def beside(folder, rounds, patterns, room, day):
    """Practice runs beside Prophet: every run's score, then users, pods and poor service over time."""
    place, arms = study.KIT / "results" / folder, [("seeded", room, "Ours, seeded forecast"), ("prophet", 0.5, "Prophet (50%)"), ("hpa_rate", 0.85, "Kubernetes, request rate (85%)")]
    note = SHOP.replace("TRIAL RUNS", "PRACTICE RUNS").replace("6 and 7", " and ".join(map(str, patterns)))
    both = [tune.scores(d) for d in rounds]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU + ", all services")):
        ax = axes[i]
        for y, (arm, v, _) in enumerate(reversed(arms)):
            runs = [(p, b[arm, v][p]) for b in both for p in patterns]
            mean, shade = st.mean(r[i] for _, r in runs), plot.BLUE if arm == "seeded" else plot.OTHER
            ax.plot([mean, mean], [y - 0.3, y + 0.3], color=plot.INK, linewidth=2, label="Mean" if y == 0 else None)
            for n, (p, r) in enumerate(runs):
                ax.plot(r[i], y + 0.16 * (n - 1.5), MARKS[patterns.index(p)], color=shade, markersize=8, markeredgecolor="white", clip_on=False, zorder=3,
                        label=f"Pattern {p}" if y == 0 and n < 2 else None)
            ax.annotate(f"{mean:,.0f}", (1, y), xycoords=("axes fraction", "data"), ha="right", va="center", color=plot.INK)
        ax.set_xlim(0, 1.16 * max(b[a, v][p][i] for b in both for a, v, _ in arms for p in patterns))
        ax.set_xlabel(label)
    axes[0].set_yticks(range(len(arms)), [n for _, _, n in reversed(arms)], color=plot.INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper right", ncols=3)
    fig.supxlabel(note + "\nEach mark is one run of ten minutes. Numbers at the right: means. Lower is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, place, "practice", f"Shop: 12 practice runs beside Prophet, {day}", "")

    fig, axes = plt.subplots(len(arms) + 1, 2, figsize=(11, 8.2), sharex=True, sharey="row", layout="constrained")
    for col, p in enumerate(patterns):
        knots = json.loads((study.HERE / f"patterns/launch-{p}.json").read_text())["knots"]
        axes[0][col].plot([t for t, _ in knots], [study.USERS * r / max(x for _, x in knots) for _, r in knots], color=plot.SOFT, linewidth=1.5)
        axes[0][col].set_title(f"Traffic: Azure pattern {p}", fontweight="bold")
        for ax, (arm, v, name) in zip(axes[1:, col], arms):
            run = rounds[0] / f"{arm}-{v:.2f}-pattern-{p}"
            began, bad = float((run / "start.txt").read_text()), study.poor_seconds(run)
            for b, poor in enumerate(bad):
                if poor:
                    ax.axvspan(b * study.BIN, (b + 1) * study.BIN, color=plot.SHORT, linewidth=0, label="Poor service")
            rows = [(float(r["epoch"]) - began, sum(int(r[f"{s}_ready"]) for s in study.manifests.SERVICES)) for r in csv.DictReader((run / "pods.csv").open())]
            ax.step(*zip(*[r for r in rows if 0 <= r[0] < study.WINDOW]), where="post", color=plot.BLUE, linewidth=2, label="Pods ready, all services")
            ax.set_title(f"{name}: {study.BIN * sum(bad)} s poor", color=plot.INK)
            ax.set_ylim(0, 26)
        axes[-1][col].set_xlabel("Seconds after launch")
    axes[0][0].set_ylabel("Users")
    for ax in axes[1:, 0]:
        ax.set_ylabel("Pods")
    seen = {label: h for ax in axes.flat for h, label in zip(*ax.get_legend_handles_labels())}
    fig.legend(seen.values(), seen.keys(), loc="outside upper right", ncols=2)
    fig.supxlabel(note + "\nFirst of the two runs of each. The scores of both are in practice.png.", fontsize=8, color=plot.SOFT)
    plot.save(fig, place, "over-time", "Shop: pods and poor service over time", "")


def slowdown():
    """CPU for each storefront request, from capacity.py."""
    def cost(name):
        r = json.loads((study.SLOWDOWN.parent / f"step-{name}.json").read_text())
        return 1000 * r["cpu"]["storefront"] / sum(n for b, n in r["answered"].items() if b.startswith("r_storefront_"))
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True, layout="constrained")
    for ax, names, ticks, title, label in (
            (axes[0], [f"shop-{u}" for u in (150, 300, 600)], ["150 users,\n1 pod", "300 users,\n2 pods", "600 users,\n3 pods"], "The whole shop grows", "Users and storefront pods"),
            (axes[1], [f"burn-{b}" for b in (0, 2, 4)], ["0", "2", "4"], "Same 300 users and 2 pods, busier laptop", "Processors kept busy by something else")):
        bars = ax.bar(ticks, [cost(n) for n in names], width=0.5, color=plot.BLUE)
        ax.bar_label(bars, fmt="%.2f", padding=3, color=plot.INK)
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel(label)
    axes[0].set_ylabel("CPU for each request (ms)")
    axes[0].set_ylim(0, 5.2)
    fig.supxlabel("Application: e-commerce shop (12 services), storefront service, steady users for 90 s.  A MEASUREMENT, NOT A RESULT. No autoscaler was running.", fontsize=8, color=plot.SOFT)
    plot.save(fig, study.KIT / "results/shop-practice-runs", "slowdown", "Shop: a busier laptop makes each request cost more CPU", "")


def main():
    practice()
    if tune.BESIDE_ROUNDS[-1].is_dir():
        beside("shop-prophet-runs", tune.BESIDE_ROUNDS, tune.BESIDE_PATTERNS, 2.0, "31 December 2026")
    if tune.AGAIN_ROUNDS[-1].is_dir():
        beside("shop-again-runs", tune.AGAIN_ROUNDS, tune.AGAIN_PATTERNS, 2.5, "1 January 2027")
    slowdown()
    found = tune.scores()
    ideal = st.mean(tune.ideal(json.loads(study.COSTS.read_text()), json.loads((study.HERE / f"patterns/launch-{p}.json").read_text())["knots"]) for p in PATTERNS)
    settings(found, ideal)
    compared(found)
    forecast(found)
    over_time(found)
    if (tune.TRIALS.parent / "memory-check").is_dir():
        repeats(found, tune.scores(tune.TRIALS.parent / "memory-check"))
    checks = [p.parent.parent for p in Path(study.HERE.parents[1] / "second-app/fit").glob("*/*/found.json")]
    if checks:
        tickets(max(checks))


if __name__ == "__main__":
    main()
