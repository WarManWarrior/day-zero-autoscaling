"""Draw the pilot's graphs from the raw files. Needs matplotlib.

usage: python plot.py all [OUT_DIR]               from this folder: every graph the data allows, into results/graphs
       python plot.py runs RUNS_DIR OUT_DIR       every run over time, then time short, CPU, latency and failures
       python plot.py tuning prep.json OUT_DIR    the tuning runs, labelled as practice
       python plot.py capacity RUNS_DIR/capacity.json OUT_DIR
Add --second for the second round, or --real for the first launch with real traffic: "all" then reads and writes in its folder.
Add --note "text" to print a warning on every graph, for example for made-up data.

What counts as short of capacity comes from judge.py. Each run's shaded seconds are checked against judge.score.
"""
import argparse
import csv
import json
import os
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import judge
import real_launch
import round2

NAMES = {"ours": "Ours", "reactive_costs": "Ours, no forecast", "hpa_rate": "Kubernetes, request rate",
         "hpa_cpu": "Kubernetes, CPU", "prophet": "Prophet"}
UNITS = {"ours": "{}", "reactive_costs": "{}", "hpa_rate": "{}/s", "hpa_cpu": "{}%", "prophet": "{} s ahead"}
ROUND2 = {"ours2": "Ours", "ours2_costs": "Ours, new costs only", "ours2_old_costs": "Ours, pilot's costs",
          "ours2_no_forecast": "Ours, no forecast", "ours2_old_costs_check": "Ours, pilot's costs, live check",
          "hpa_rate": "Kubernetes, request rate", "hpa_rate_reset": "Kubernetes, rate, reset for v2",
          "hpa_cpu": "Kubernetes, CPU", "prophet": "Prophet"}
OURS, SECOND = judge.OURS, False                         # main() changes both for the second round
SITUATIONS = {"launch": "First launch", "release": "Costlier release", "trace": "First launch, real traffic pattern"}
INK, SOFT, GRID, OTHER = "#191919", "#666666", "#e6e6e6", "#8c8c8c"
BLUE, ORANGE, SHORT = "#257de0", "#f47230", "#f6b7b7"
MAX_PODS = 12
plt.rcParams.update({
    "font.size": 9, "font.family": "DejaVu Sans", "text.color": INK, "axes.labelcolor": SOFT, "axes.edgecolor": GRID,
    "axes.titlesize": 9, "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8, "xtick.color": SOFT,
    "ytick.color": SOFT, "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False, "svg.fonttype": "none"})


def colour(arm):
    return BLUE if arm == OURS else OTHER


def names(situation):
    """The autoscalers compared in this situation."""
    if not SECOND:
        return NAMES
    return {a: ROUND2[a] for a in ROUND2 if a in (*round2.OWN[situation], *round2.RIVALS[situation])}


def save(fig, out, name, title, note):
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold")
    if note:
        fig.text(0.5, 0.5, note, ha="center", va="center", fontsize=34, color="#b3261e", alpha=0.35, rotation=20)
    out.mkdir(parents=True, exist_ok=True)
    for kind in ("png", "svg"):
        fig.savefig(out / f"{name}.{kind}", dpi=200, facecolor="white")
    plt.close(fig)
    print(out / f"{name}.png")


def needed(rate, ready, capacity):
    """Fewest pods judge.py would accept, given which versions are taking traffic now."""
    serving = {v: 1 for v, n in ready.items() if n} or {"v1": 1}
    for pods in range(1, MAX_PODS + 1):
        if all(rate <= judge.line([[0, 0]] + capacity[v], pods) for v in serving):
            return pods
    return MAX_PODS + 1


def timeline(run, capacity):
    """Per second: planned requests/s, pods needed, pods ready, and whether that is short."""
    knots, t0 = json.loads((run / "knots.json").read_text()), float((run / "start.txt").read_text())
    rows, series = {}, []
    for r in csv.DictReader((run / "pods.csv").open()):
        rows[int(float(r["epoch"]) - t0 + 1000) - 1000] = r
    for t in range(judge.WINDOW):
        r = next(rows[t - k] for k in range(4) if t - k in rows)      # as in judge.score
        rate, ready = judge.line(knots, t), {v: int(r[f"ready_{v}"]) for v in ("v1", "v2")}
        series.append((rate, needed(rate, ready, capacity), sum(ready.values()), judge.is_short(rate, ready, capacity)))
    if sum(s[3] for s in series) != judge.score(run, capacity)[0]:
        raise SystemExit(f"{run}: the graph and judge.py disagree on the time short")
    return series


def seeds_of(folder):
    return sorted((p.name for p in folder.iterdir()), key=int)


def over_time(root, situation, capacity, out, note):
    seeds, ticks, arms = seeds_of(root / situation / OURS), range(judge.WINDOW), names(situation)
    fig, axes = plt.subplots(len(arms) + 1, len(seeds), figsize=(2.6 * len(seeds) + 1, 1.7 * len(arms) + 2.5), sharex=True, sharey="row",
                             squeeze=False, layout="constrained")
    for col, seed in enumerate(seeds):
        for row, arm in enumerate(arms, 1):
            rate, need, ready, short = zip(*timeline(root / situation / arm / seed, capacity))
            ax = axes[row][col]
            ax.fill_between(ticks, 0, 1, where=short, step="post", color=SHORT, linewidth=0, transform=ax.get_xaxis_transform())
            ax.step(ticks, need, where="post", color=INK, linewidth=1.2)
            ax.step(ticks, ready, where="post", color=BLUE, linewidth=2)
            ax.set_ylim(0, MAX_PODS + 1)
            ax.set_yticks([0, 4, 8, 12])
            ax.set_title(f"{sum(short)} s short", color=SOFT)
        axes[0][col].plot(ticks, rate, color=SOFT, linewidth=1.5)
        axes[0][col].set_ylim(0, 1.15 * max(rate))
        axes[0][col].set_title(f"{'Azure app' if situation == 'trace' else 'Seed'} {seed}", fontweight="bold")
        axes[-1][col].set_xlabel("Seconds after " + ("the release" if situation == "release" else "launch"))
        axes[-1][col].set_xticks([0, 200, 400, 600])
    for row, label in enumerate(["Traffic\n(requests/s)"] + [n.replace(", ", ",\n") + "\n(pods)" for n in arms.values()]):
        axes[row][0].set_ylabel(label, color=INK)
    fig.legend(handles=[plt.Line2D([], [], color=BLUE, linewidth=2, label="Pods ready"),
                        plt.Line2D([], [], color=INK, linewidth=1.2, label="Pods needed"),
                        plt.Rectangle((0, 0), 1, 1, color=SHORT, label="Short of capacity")],
               loc="outside upper right", ncols=3)
    save(fig, out, f"over-time-{situation}", f"{SITUATIONS[situation]}: every run, second by second", note)


def fit_from_zero(axes, rows):
    """One x scale per row, from zero to past the largest value in any of its panels."""
    for ax_row, values in zip(axes, rows):
        ax_row[0].set_xlim(0, 1.12 * max(values) or 1)


def dots(ax, arms, values, unit, limit=None):
    """One row per autoscaler: a dot per run and a tick at the mean."""
    for y, arm in enumerate(reversed(arms)):
        ax.scatter(values[arm], [y] * len(values[arm]), s=42, color=colour(arm), alpha=0.75, edgecolors="white", linewidths=1, zorder=3)
        mean = st.mean(values[arm])
        ax.plot([mean, mean], [y - 0.28, y + 0.28], color=INK, linewidth=2, zorder=4)
        ax.annotate(f"{mean:{unit}}", (mean, y + 0.3), ha="center", va="bottom", fontsize=8)
    ax.set_yticks(range(len(arms)), reversed(arms.values()), color=INK)
    ax.set_ylim(-0.5, len(arms) - 0.2)
    ax.grid(axis="y", visible=False)
    if limit is not None:
        ax.axvline(limit, color=SOFT, linewidth=1.5, linestyle=(0, (4, 3)), zorder=2)
        ax.annotate(f" rule's limit {limit:{unit}}", (limit, -0.47), fontsize=8, color=SOFT, va="bottom")


def summary(root, situations, capacity, out, note):
    fig, axes = plt.subplots(2, len(situations), figsize=(5.4 * len(situations), 6.4), squeeze=False, layout="constrained",
                             sharey=not SECOND, sharex="row")
    shown = [[], []]
    for col, sit in enumerate(situations):
        arms = names(sit)
        scores = {a: [judge.score(root / sit / a / s, capacity) for s in seeds_of(root / sit / OURS)] for a in arms}
        short, cores = ({a: [r[i] for r in v] for a, v in scores.items()} for i in (0, 1))
        best = min(round2.RIVALS[sit] if SECOND else judge.COUNTED, key=lambda a: st.mean(short[a]))
        rival = st.mean(short[best])
        limits = max(0, min((1 - judge.MIN_CUT) * rival, rival - judge.MIN_SECONDS)), judge.MAX_CPU * st.mean(cores[best])
        for row, values in enumerate((short, cores)):
            dots(axes[row][col], arms, values, ",.0f", limits[row])
            shown[row] += [limits[row], *(x for v in values.values() for x in v)]
        axes[0][col].set_title(f"{SITUATIONS[sit]}\nBest competitor: {arms[best]}", fontweight="bold")
        axes[0][col].set_xlabel(f"Seconds short of capacity, of {judge.WINDOW}")
        axes[1][col].set_xlabel("CPU allocated (core-seconds)")
    fit_from_zero(axes, shown)
    fig.supxlabel("Dot: one run. Black tick and number: mean. To pass, our mean must be at or left of both limits and win every pair.",
                  fontsize=8, color=SOFT)
    save(fig, out, "summary", "Time short of capacity and CPU used", note)


def supporting(root, situations, out, note):
    measures = [("http_req_duration", "p(95)", 1, "95th percentile response time (ms)", ",.0f"),
                ("http_req_duration", "p(99)", 1, "99th percentile response time (ms)", ",.0f"),
                ("http_req_failed", "rate", 100, "Failed requests (%)", ".1f")]
    fig, axes = plt.subplots(3, len(situations), figsize=(5.4 * len(situations), 9.4), squeeze=False, layout="constrained",
                             sharey=not SECOND, sharex="row")
    shown = [[], [], []]
    for col, sit in enumerate(situations):
        arms = names(sit)
        k6 = {a: [json.loads((root / sit / a / s / "k6-summary.json").read_text())["metrics"]
                  for s in seeds_of(root / sit / OURS)] for a in arms}
        for row, (metric, stat, scale, label, unit) in enumerate(measures):
            key = metric + "{phase:measured}"
            values = {a: [m[key]["values"][stat] * scale for m in v] for a, v in k6.items()}
            dots(axes[row][col], arms, values, unit)
            shown[row] += [x for v in values.values() for x in v]
            axes[row][col].set_xlabel(label)
        axes[0][col].set_title(SITUATIONS[sit], fontweight="bold")
    fit_from_zero(axes, shown)
    save(fig, out, "supporting", "Response times and failures (not part of the success rule)", note)


def tuning(prep, out, note):
    state = json.loads(prep.read_text())
    arms = {a: n for a, n in (ROUND2 if SECOND else NAMES).items() if a in state["tuning"]}
    fig, axes = plt.subplots(1, len(arms), figsize=(3 * len(arms), 4), sharex=True, sharey=True, layout="constrained")
    for ax, (arm, name) in zip(axes, arms.items()):
        for value, runs in state["tuning"][arm].items():
            short, cpu = zip(*(runs.values() if SECOND else runs))       # the second round has one of each situation
            chosen = float(value) == float(state["chosen"][arm])
            ax.scatter(cpu, short, s=22, color=OTHER, alpha=0.6, linewidths=0, zorder=2)
            ax.scatter(st.mean(cpu), st.mean(short), s=70, color=BLUE if chosen else OTHER, edgecolors="white", linewidths=1.5, zorder=3)
            ax.annotate(("{}" if SECOND else UNITS[arm]).format(value) + (" chosen" if chosen else ""), (st.mean(cpu), st.mean(short)), va="center",
                        xytext=(0, -14 if chosen else 13), textcoords="offset points", ha="center", fontsize=8,
                        fontweight="bold" if chosen else "normal")
        ax.axvline(1.35, color=SOFT, linewidth=1.5, linestyle=(0, (4, 3)), zorder=1)
        ax.set_title(name, fontweight="bold")
        ax.set_xlabel("CPU used / ideal CPU")
        ax.margins(x=0.2, y=0.15)
    axes[0].set_ylabel("Seconds short of capacity")
    axes[0].set_ylim(bottom=-12)
    axes[0].annotate("CPU limit 1.35 ", (1.35, 1), xycoords=("data", "axes fraction"), ha="right", va="top", fontsize=8, color=SOFT)
    save(fig, out, "tuning-practice", "Practice runs used to pick settings: " + ("one first launch and one release each" if SECOND else "first launch only, two runs each") + ". Not results", note)


def checks(prep, out, note):
    """The set-up checks, failed ones included. Each is a pair: p95 in ms and CPU seconds per request."""
    state = json.loads(prep.read_text())
    rows = {"Noise: identical runs": list(state.get("noise", {}).values()),
            "Noise: failed pair, set aside": list(state.get("noise_failed", {}).get("values", {}).values()),
            "Interference: load processors quiet": state.get("interference", {}).get("quiet", []),
            "Interference: load processors busy": state.get("interference", {}).get("busy", [])}
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4), sharey=True, layout="constrained")
    for ax, i, scale, label in ((axes[0], 0, 1, "95th percentile response time (ms)"), (axes[1], 1, 1000, "CPU per request (ms)")):
        for y, runs in enumerate(reversed(rows.values())):
            ax.scatter([r[i] * scale for r in runs], [y] * len(runs), s=60, color=BLUE, alpha=0.6, edgecolors="white", linewidths=1, zorder=3)
        ax.set_yticks(range(len(rows)), reversed(rows), color=INK)
        ax.set_ylim(-0.5, len(rows) - 0.5)
        ax.set_xlim(0, 1.08 * max(r[i] * scale for runs in rows.values() for r in runs))
        ax.set_xlabel(label)
    fig.supxlabel("One dot per run. Limits: identical runs within 10% of each other; quiet and busy averages within 5%.", fontsize=8, color=SOFT)
    save(fig, out, "checks", "Set-up checks: dots in a group should sit on top of each other", note)


def capacity_graph(capacity, out, note):
    fig, ax = plt.subplots(figsize=(7, 4.4), layout="constrained")
    for version, name, c in (("v1", "Version 1", BLUE), ("v2", "Version 2 (costlier)", ORANGE)):
        pods, rate = zip(*capacity[version])
        ax.plot([0, pods[-1]], [0, rate[0] / pods[0] * pods[-1]], color=c, linewidth=1.2, linestyle=(0, (4, 3)), alpha=0.7)
        ax.plot(pods, rate, color=c, linewidth=2, marker="o", markersize=7, markeredgecolor="white", label=name)
        ax.annotate(f"{rate[-1]:,}", (pods[-1], rate[-1]), xytext=(7, 0), textcoords="offset points", va="center")
    ax.plot([], [], color=SOFT, linewidth=1.2, linestyle=(0, (4, 3)), label="If pods never slowed each other")
    ax.set_xlabel("Pods running")
    ax.set_ylabel("Requests/s carried")
    ax.set_xticks(range(0, MAX_PODS + 1, 2))
    ax.set_xlim(0, MAX_PODS + 1)
    ax.set_ylim(0, None)
    ax.yaxis.set_major_formatter("{x:,.0f}")
    ax.legend(loc="upper left")
    save(fig, out, "capacity", "Load tests: what a fixed number of pods can carry", note)


def all_runs(root, out, note):
    capacity = json.loads((root / "capacity.json").read_text())
    situations = [s for s in SITUATIONS if (root / s).exists()]
    for s in situations:
        over_time(root, s, capacity, out, note)
    summary(root, situations, capacity, out, note)
    supporting(root, situations, out, note)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["all", "runs", "tuning", "capacity"])
    p.add_argument("source", type=Path, nargs="?", default=Path("results/graphs"))
    p.add_argument("out", type=Path, nargs="?")
    p.add_argument("--note", default="")
    p.add_argument("--second", action="store_true")
    p.add_argument("--real", action="store_true")
    a = p.parse_args()
    if a.second:
        global OURS, SECOND
        OURS, SECOND = round2.OURS, True
        if a.what == "all":
            os.chdir(round2.ROOT)
    if a.real and a.what == "all":
        os.chdir(real_launch.ROOT)
    if a.what == "all":
        prep, state = Path("prep.json"), json.loads(Path("prep.json").read_text())
        capacity_graph({v: sorted([int(n), rate] for n, rate in c.items()) for v, c in state["capacity"].items()}, a.source, a.note)
        checks(prep, a.source, a.note)
        if "chosen" in state:
            tuning(prep, a.source, a.note)
        # As in summarise.py: no pilot graph until every run is in.
        if len(list(Path("runs").glob("*/*/*/done"))) >= (round2.COMPARED if SECOND else real_launch.COMPARED if a.real else 50):
            all_runs(Path("runs"), a.source, a.note)
    elif a.out is None:
        p.error("OUT_DIR is missing")
    elif a.what == "tuning":
        tuning(a.source, a.out, a.note)
    elif a.what == "capacity":
        capacity_graph(json.loads(a.source.read_text()), a.out, a.note)
    else:
        all_runs(a.source, a.out, a.note)


if __name__ == "__main__":
    main()
