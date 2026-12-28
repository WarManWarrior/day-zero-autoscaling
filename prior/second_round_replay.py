"""Arithmetic, not a run: how many pods would costs that depend on the pod count have asked for in the pilot?

usage: python prior/second_round_replay.py        (from the repository root; needs nothing but Python)
It takes the request rates that our method really saw in each pilot run, once traffic had settled, and replays them through the
unmodified limits in day_zero.py. The slowdown per pod comes from the pilot's load tests, standing in for a measurement that doesn't exist yet.
So this chooses which settings to try. It is not evidence that they work.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "pilot"
sys.path.insert(0, str(ROOT / "controllers"))
from day_zero import ReplicaLimits  # noqa: E402

CAPACITY = json.loads((ROOT / "runs/capacity.json").read_text())


def slowdown(version, pods):
    """How much more CPU a request takes with this many pods than with one."""
    points = [(n, CAPACITY[version][0][1] / (c / n)) for n, c in CAPACITY[version]]
    for (n0, s0), (n1, s1) in zip(points, points[1:]):
        if pods <= n1:
            return s0 + (s1 - s0) * (pods - n0) / (n1 - n0)
    return points[-1][1]


def settled_pods(situation, version, fill, seed):
    run, limits, pods = ROOT / f"runs/{situation}/ours/{seed}", ReplicaLimits(), {"v1": 4, "v2": 5}[version]
    start, cores = float((run / "start.txt").read_text()), json.loads((ROOT / f"costs/{version}.json").read_text())["pod_cores"]
    for text in (run / "scaler.log").read_text().splitlines():
        d = json.loads(text) if text.startswith("{") else {}
        if d.get("event") == "decision" and 100 < d["time"] - start < 590:
            alone = d["demand_cores"] / (cores * fill)
            need = next((n / 100 for n in range(100, 1201) if n / 100 >= alone * slowdown(version, n / 100)), 12)
            pods = limits.settle(d["time"], need, pods)
    return pods


if __name__ == "__main__":
    for situation, version, enough in (("launch", "v1", 4), ("release", "v2", 8)):
        print(f"{situation}: about {enough} pods are enough at peak")
        for fill in (0.75, 0.80, 0.85, 0.90, 0.95):
            print(f"  fill {fill:.2f}: {[settled_pods(situation, version, fill, s) for s in range(1, 6)]}")
