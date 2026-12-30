"""Measure what each passenger action costs in every service, on a running Train Ticket (manifests.py) with one pod each and no other traffic.

  python3 measure.py            writes costs.json, in the format shop/study/scaler.py reads

Each action is repeated four at a time, and every pod's own CPU counter is read before and after. A busy pod may need more per request, so the
costs must be checked with full pods before an autoscaler uses them, as the shop's were. Memory is the most each pod held during all of
this. Java keeps what it once used, so it can't be split by action here.
Set KUBECTL if kubectl isn't on this machine, for example KUBECTL="docker exec -i k3s kubectl".
"""
import json
import os
import shlex
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from manifests import ACTIONS, CORES, MEMORY, NAMESPACE, SERVICES
from train_ticket import Passenger

KUBECTL = shlex.split(os.getenv("KUBECTL", "kubectl"))
READ = "cat /sys/fs/cgroup/cpu.stat 2>/dev/null || cat /sys/fs/cgroup/cpuacct/cpuacct.usage"
PEAK = "cat /sys/fs/cgroup/memory.peak 2>/dev/null || cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes"
NAMES = {"log in": "login", "list stations": "stations", "search fast trains": "search", "search other trains": "search_other", "my contacts": "contacts",
         "insurance types": "insurance", "food on the train": "food", "my orders": "orders", "book": "book"}      # paying and cancelling: not in the load


def kubectl(*args):
    return subprocess.run([*KUBECTL, "-n", NAMESPACE, *args], capture_output=True, text=True, check=True).stdout


def in_all(command):
    with ThreadPoolExecutor(8) as pool:
        return dict(zip(SERVICES, pool.map(
            lambda s: (kubectl("exec", f"deploy/ts-{s}-service", "-c", f"ts-{s}-service", "--", "sh", "-c", command).split(), time.monotonic()), SERVICES)))


def cpu():
    return {s: ((int(w[1]) / 1e6 if w[0] == "usage_usec" else int(w[0]) / 1e9), t) for s, (w, t) in in_all(READ).items()}


def startup():
    """Seconds one pod takes, started alone."""
    out = {}
    for s in SERVICES:
        kubectl("rollout", "restart", f"deploy/ts-{s}-service")
        kubectl("rollout", "status", f"deploy/ts-{s}-service", "--timeout=300s")
        pods = json.loads(kubectl("get", "pods", "-l", f"app=ts-{s}-service", "-o", "json"))["items"]
        pod = max(pods, key=lambda p: p["metadata"]["creationTimestamp"])
        ready = next(c["lastTransitionTime"] for c in pod["status"]["conditions"] if c["type"] == "Ready")
        out[s] = (datetime.fromisoformat(ready) - datetime.fromisoformat(pod["metadata"]["creationTimestamp"])).total_seconds()
        print(f"{s} started in {out[s]:.0f} s", flush=True)
    return out


def main(door="http://localhost:30080", count=100):
    started = startup()
    time.sleep(20)
    passenger = Passenger(door)

    def repeat(action, n):
        with ThreadPoolExecutor(4) as pool:
            for reply in pool.map(lambda _: passenger.call(*action), range(n)):
                if reply["status"] != 1:
                    raise SystemExit(f"{action[1]} failed: {reply['msg']}")
    actions = {NAMES[n]: a for n, a in passenger.actions().items()}
    for a in actions.values():
        repeat(a, 200)                                  # Java gets faster as it warms up
    first = cpu()
    time.sleep(20)
    second = cpu()
    idle = {s: (second[s][0] - first[s][0]) / (second[s][1] - first[s][1]) for s in SERVICES}
    costs = {s: {} for s in SERVICES}
    for name, action in actions.items():
        n = count // 4 if name == "book" else count
        before = cpu()
        repeat(action, n)
        after = cpu()
        used = {s: (after[s][0] - before[s][0] - idle[s] * (after[s][1] - before[s][1])) / n for s in SERVICES}
        for s in SERVICES:
            costs[s][f"r_door_{name}"] = round(max(used[s], 1e-6), 7) if used[s] > 0.0003 else 1e-9     # less than 0.3 ms is background noise
        print(f"{name}: {1000 * sum(used.values()):.0f} ms", flush=True)
    peak = {s: int(w[0]) / 2**20 for s, (w, _) in in_all(PEAK).items()}
    for s in SERVICES:
        for a in ACTIONS:
            costs[s].setdefault(f"r_door_{a}", 1e-9)
    (Path(__file__).parent / "costs.json").write_text(json.dumps({f"ts-{s}-service": {
        "cpu_seconds": costs[s], "pod_cores": CORES, "startup_seconds": started[s], "peak_mb": round(peak[s]), "limit_mb": MEMORY} for s in SERVICES}, indent=1))
    print(f"peak memory: {sum(peak.values()):.0f} MB in all, most in {max(peak, key=peak.get)} ({max(peak.values()):.0f} MB)")


if __name__ == "__main__":
    main()
