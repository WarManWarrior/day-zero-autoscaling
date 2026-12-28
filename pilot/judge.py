"""Apply the pilot's success rule to the raw run files. Standard library only.

usage: python judge.py RUNS_DIR          needs RUNS_DIR/capacity.json and one folder per run,
                                         RUNS_DIR/<situation>/<autoscaler>/<seed>/ holding
  knots.json   planned request rate, written by load.js: [[second, requests/s], ...]
  start.txt    epoch second at which t=0 falls, written by run_one.sh
  pods.csv     one row a second from recorder.py: epoch,ready_v1,ready_v2,allocated_pods
capacity.json  {"v1": [[pods, requests/s], ...], "v2": [...]} from the fixed-replica tests
"""
import csv
import itertools
import json
import statistics as st
import sys
from pathlib import Path

OURS, COUNTED = "ours", ("hpa_cpu", "hpa_rate", "prophet")   # "reactive_costs" is reported, not counted
MIN_CUT, MAX_CPU, MIN_SECONDS, POD_CORES, WINDOW = 0.30, 1.10, 10, 0.5, 600


def line(points, x):
    """Straight-line interpolation, flat beyond both ends."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def is_short(rate, ready, capacity):
    """True if any version now taking traffic gets more per pod than it can carry."""
    n = sum(ready.values())
    if n == 0:
        return rate > 0
    return any(rate > line([[0, 0]] + capacity[v], n) for v, k in ready.items() if k)


def score(run, capacity):
    if (run / "INVALID").exists():
        raise SystemExit(f"{run} is marked INVALID; move it aside and repeat that seed")
    knots = json.loads((run / "knots.json").read_text())
    t0, rows = float((run / "start.txt").read_text()), {}
    for r in csv.DictReader((run / "pods.csv").open()):
        rows[int(float(r["epoch"]) - t0 + 1000) - 1000] = r
    filled = {}
    for t in range(WINDOW):          # carry a real reading over a gap of at most 3 s
        back = next((rows[t - k] for k in range(4) if t - k in rows), None)
        if back is None:
            raise SystemExit(f"{run}: no pod record near second {t}; the run is invalid")
        filled[t] = back
    short = cores = 0
    for t in range(WINDOW):
        r = filled[t]
        short += is_short(line(knots, t), {v: int(r[f"ready_{v}"]) for v in ("v1", "v2")}, capacity)
        cores += int(r["allocated_pods"]) * POD_CORES
    return short, cores


def sign_flip(diffs):
    """Exact one-sided paired p-value: could these differences arise if order were arbitrary?"""
    flips = list(itertools.product((1, -1), repeat=len(diffs)))
    return sum(sum(s * d for s, d in zip(f, diffs)) >= sum(diffs) - 1e-9 for f in flips) / len(flips)


def verdict(cut, saved, cpu, wins, n):
    if n not in (5, 10):
        return "INCOMPLETE"
    cut, saved, cpu = cut + 1e-9, saved + 1e-9, cpu - 1e-9      # a result exactly on a limit meets it, whatever the rounding
    if cut >= MIN_CUT and saved >= MIN_SECONDS and cpu <= MAX_CPU and wins >= (5 if n == 5 else 9):
        return "PASS"
    return "ADD 5 RUNS" if n == 5 and cut >= 0.15 and saved >= MIN_SECONDS and cpu <= 1.20 else "FAIL"


def main(root, ours=OURS, counted=None, title="PILOT", scale=1.0, situations=("launch", "release"), zero_ties=False):
    """counted: the competitors in each situation, if they differ from the pilot's. scale: what if every capacity were this many
    times what was measured? zero_ties: a pair in which neither was ever short doesn't count against ours, if it won at least 3 others."""
    capacity = {v: [[n, c * scale] for n, c in points] for v, points in json.loads((root / "capacity.json").read_text()).items()}
    results = []
    for sit in situations:
        data = {a.name: {s.name: score(s, capacity) for s in sorted(a.iterdir())} for a in sorted((root / sit).iterdir())}
        rivals = counted[sit] if counted else COUNTED
        seeds = sorted(data[ours])
        for a in (*rivals, *data):
            if sorted(data.get(a, {})) != seeds:
                raise SystemExit(f"{sit}: {a} does not have the same seeds as {ours}")
        mean = {a: [st.mean(r[s][i] for s in seeds) for i in (0, 1)] for a, r in data.items()}
        print(f"\n{sit}, {len(seeds)} seeds\n{'autoscaler':12s} {'s short':>8s} {'core-s':>8s} {'cut by ours':>12s} {'wins':>5s} {'p':>7s}")
        for a, (s, c) in sorted(mean.items(), key=lambda x: x[1][0]):
            d = [data[a][k][0] - data[ours][k][0] for k in seeds]
            extra = "" if a == ours else f" {1 - mean[ours][0] / s if s else 0:12.0%} {sum(x > 0 for x in d):3d}/{len(d)} {sign_flip(d):7.4f}"
            print(f"{a:12s} {s:8.1f} {c:8.0f}{extra}")
        best = min(rivals, key=lambda a: mean[a][0])
        cut = 1 - mean[ours][0] / mean[best][0] if mean[best][0] else 0
        saved, cpu = mean[best][0] - mean[ours][0], mean[ours][1] / mean[best][1]
        wins = sum(data[best][k][0] > data[ours][k][0] for k in seeds)
        if zero_ties and wins >= 3:
            wins += sum(data[best][k][0] == data[ours][k][0] == 0 for k in seeds)
        results.append(verdict(cut, saved, cpu, wins, len(seeds)))
        print(f"best competitor {best}: {cut:.0%} less time short ({saved:.0f} s), CPU x{cpu:.2f} -> {results[-1]}")
    final = next((v for v in ("INCOMPLETE", "FAIL", "ADD 5 RUNS") if v in results), "PASS")
    print(f"\n{title}:", final)
    return final


if __name__ == "__main__":
    main(Path(sys.argv[1]))
