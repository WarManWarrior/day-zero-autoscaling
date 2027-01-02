"""Graphs and the table of all runs for the judged test (docs/JUDGED_SHOP.md), into pilot/results/judged-shop/. Needs matplotlib.

  python3 judged_plot.py
"""
import csv
import json
import statistics as st
from datetime import datetime, timedelta, timezone

import judged
from tune import study

import plot  # the pilot's colours and style
import matplotlib.pyplot as plt

OUT = study.KIT / "results/judged-shop"
NAMES = {"seeded": "Ours", "hpa_rate_topup": "Kubernetes, request rate,\nwith our CPU top-up*", "prophet": "Prophet", "hpa_cpu": "Kubernetes, CPU",
         "seeded_alone": "Ours without the CPU top-up*", "hpa_rate": "Kubernetes, request rate"}       # * not a competitor
OURS = "seeded", "seeded_alone"
MARKS = dict(zip(judged.PATTERNS, "osD^v"))
SHOP = "Application: e-commerce shop (12 services), first launch, up to 600 users, Azure traffic patterns 11 to 15. JUDGED RUNS, 1 and 2 January 2027."
POOR, CPU = f"Seconds of poor service, of {study.WINDOW}", "CPU set aside, all services (core-seconds)"


def folder(n, arm, p):
    return judged.ROUNDS[n] / f"{arm}-{judged.ARMS[arm][0]:.2f}-pattern-{p}"


def summary(data, mean, best):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True, layout="constrained")
    for i, label in enumerate((POOR, CPU)):
        ax = axes[i]
        for y, arm in enumerate(reversed(NAMES)):
            for k, p in enumerate(judged.PATTERNS):
                for r in data[arm][p]:
                    ax.plot(r[i], y + 0.13 * (k - 2), MARKS[p], color=plot.BLUE if arm in OURS else plot.OTHER, markersize=6, markeredgecolor="white", clip_on=False, zorder=3)
            ax.plot([mean[arm][i]] * 2, [y - 0.38, y + 0.38], color=plot.INK, linewidth=2)
            ax.annotate(f"{mean[arm][i]:,.0f}", (1.01, y), xycoords=("axes fraction", "data"), va="center", fontweight="bold")
        ax.set_xlim(0, 1.05 * max(r[i] for by in data.values() for runs in by.values() for r in runs))
        ax.set_xlabel(label)
    limit = judged.MAX_CPU * mean[best][1]
    axes[1].axvline(limit, color=plot.ORANGE, linewidth=1.5, linestyle="--")
    axes[1].annotate("Limit in the rule for ours:\n10% over Prophet", (limit, 1.0), xycoords=("data", "axes fraction"), xytext=(-4, 2), textcoords="offset points", ha="right", va="bottom", color=plot.SOFT, fontsize=8)
    axes[0].set_yticks(range(len(NAMES)), reversed(NAMES.values()), color=plot.INK)
    fig.legend(handles=[plt.Line2D([], [], color=plot.INK, linewidth=2, label="Mean"), *(plt.Line2D([], [], color=plot.SOFT, marker=m, linestyle="", label=f"Pattern {p}") for p, m in MARKS.items())],
               loc="outside upper right", ncols=6)
    fig.supxlabel(SHOP + "\nEach mark is one run of ten minutes; numbers are means. Lower is better. * Shown for comparison, not a competitor in the rule.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "summary", "Shop: 90 judged runs", "")


def trade(mean):
    """Service against CPU, one mark for each autoscaler: what the borrowed top-up does to each."""
    fig, ax = plt.subplots(figsize=(8.5, 5), layout="constrained")
    for a, b in (("seeded_alone", "seeded"), ("hpa_rate", "hpa_rate_topup")):
        ax.annotate("", mean[b][::-1], mean[a][::-1], arrowprops={"arrowstyle": "->", "color": plot.SOFT, "linewidth": 1.2, "shrinkA": 8, "shrinkB": 8})
    for arm, (poor, cpu) in mean.items():
        ax.plot(cpu, poor, "o", color=plot.BLUE if arm in OURS else plot.OTHER, markersize=11, markeredgecolor="white")
        left = arm in ("seeded", "seeded_alone", "prophet")
        ax.annotate(NAMES[arm].replace(",\n", ", ").replace("*", "") if arm != "hpa_rate_topup" else "Kubernetes, request rate,\nwith our CPU top-up", (cpu, poor), xytext=(-10 if left else 10, 0), textcoords="offset points", ha="right" if left else "left", va="center")
    ax.set_xlim(3000, 4900)
    ax.set_ylim(0, 120)
    ax.set_xlabel(CPU + ", mean. The axis starts at 3,000")
    ax.set_ylabel(POOR + ", mean")
    fig.supxlabel(SHOP.replace(" JUDGED", "\nJUDGED") + " Arrows: what adding the CPU top-up did. Down and to the left is better.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "service-and-cpu", "Shop: most of the gain comes with the CPU top-up", "")


def over_time():
    fig, axes = plt.subplots(len(NAMES) + 1, 5, figsize=(14, 12.5), sharex=True, sharey="row", layout="constrained")
    for col, p in enumerate(judged.PATTERNS):
        knots = json.loads((study.HERE / f"patterns/launch-{p}.json").read_text())["knots"]
        axes[0][col].plot([t for t, _ in knots], [study.USERS * r / max(x for _, x in knots) for _, r in knots], color=plot.SOFT, linewidth=1.5)
        axes[0][col].set_title(f"Azure pattern {p}", fontweight="bold")
        for ax, arm in zip(axes[1:, col], NAMES):
            run = folder(0, arm, p)
            began, bad = float((run / "start.txt").read_text()), study.poor_seconds(run)
            for b, poor in enumerate(bad):
                if poor:
                    ax.axvspan(b * study.BIN, (b + 1) * study.BIN, color=plot.SHORT, linewidth=0)
            with (run / "pods.csv").open() as f:
                rows = [(float(r["epoch"]) - began, sum(int(r[f"{s}_ready"]) for s in study.manifests.SERVICES)) for r in csv.DictReader(f)]
            ax.step(*zip(*[r for r in rows if 0 <= r[0] < study.WINDOW]), where="post", color=plot.BLUE, linewidth=2)
            ax.set_title(f"{study.BIN * sum(bad)} s poor", color=plot.SOFT)
            ax.set_ylim(0, 30)
        axes[-1][col].set_xlabel("Seconds after launch")
    axes[0][0].set_ylabel("Users", color=plot.INK)
    for ax, name in zip(axes[1:, 0], NAMES.values()):
        ax.set_ylabel(name.replace(" without the", "\nwithout the").replace("request rate,\nwith our CPU top-up", "rate,\nwith our top-up") + "\n(pods)", color=plot.INK)
    fig.legend(handles=[plt.Line2D([], [], color=plot.BLUE, linewidth=2, label="Pods ready, all 12 services"), plt.Rectangle((0, 0), 1, 1, color=plot.SHORT, label="Poor service")],
               loc="outside upper right", ncols=2)
    fig.supxlabel(SHOP + "\nFirst of the three rounds. All 90 scores are in summary.png and runs.csv. * Not a competitor in the rule.", fontsize=8, color=plot.SOFT)
    plot.save(fig, OUT, "over-time", "Shop: pods and poor service over time, round 1", "")


def table():
    """Every run in the order it ran."""
    rows = []
    for n in range(3):
        for arm in NAMES:
            for p in judged.PATTERNS:
                run = folder(n, arm, p)
                poor, cpu = study.score(run)
                m = json.loads((run / "k6-summary.json").read_text())["metrics"]
                began = datetime.fromtimestamp(float((run / "start.txt").read_text()), timezone(timedelta(hours=5.5)))
                failed = m["http_req_failed"]["values"]
                rows.append([began.strftime("%Y-%m-%d %H:%M:%S"), n + 1, arm, p, poor, study.BIN * sum(study.poor_seconds(run, ["login"])), round(cpu),
                             round(m["http_req_duration"]["values"]["p(95)"]), failed["passes"], failed["passes"] + failed["fails"], str(run.relative_to(study.HERE.parents[1]))])
    with (OUT / "runs.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["number", "load_started_ist", "round", "autoscaler", "pattern", "poor_seconds", "poor_sign_in_seconds", "cpu_core_seconds", "p95_reply_ms", "failed_requests", "requests", "raw_data"])
        out.writerows([i, *r] for i, r in enumerate(sorted(rows), 1))


def main():
    data = {a: {p: [study.score(folder(n, a, p)) for n in range(3)] for p in judged.PATTERNS} for a in NAMES}
    mean, best, _ = judged.decide(data)
    summary(data, mean, best)
    trade(mean)
    over_time()
    table()


if __name__ == "__main__":
    main()
