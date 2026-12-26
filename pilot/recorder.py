"""Log pod state once a second, independently of every autoscaler. usage: recorder.py OUT.csv
Also logs the metrics API's CPU readings every 5 s to cpu.csv beside it, for the base paper's CPU measures.
"""
import csv
import json
import subprocess
import sys
import time
from pathlib import Path


def count(pods):
    """(ready v1, ready v2, pods holding CPU). A stopping pod holds CPU but takes no new traffic."""
    ready, held = {"v1": 0, "v2": 0}, 0
    for p in pods:
        if p["status"].get("phase") in ("Succeeded", "Failed"):
            continue
        held += 1
        ok = any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))
        if ok and "deletionTimestamp" not in p["metadata"]:
            ready[p["metadata"]["labels"]["version"]] += 1
    return ready["v1"], ready["v2"], held


def cores(quantity):
    """Kubernetes CPU quantity in cores: "250m", "1200000n", "15u" or "2"."""
    unit = {"n": 1e-9, "u": 1e-6, "m": 1e-3}.get(quantity[-1])
    return float(quantity[:-1]) * unit if unit else float(quantity)


def log_cpu(path):
    url = "/apis/metrics.k8s.io/v1beta1/namespaces/pilot/pods?labelSelector=app%3Dapp"
    got = subprocess.run(["kubectl", "get", "--raw", url], capture_output=True, text=True, check=False)
    if got.returncode == 0:
        with path.open("a", newline="") as f:
            for p in json.loads(got.stdout)["items"]:
                use = sum(cores(c["usage"]["cpu"]) for c in p["containers"])
                csv.writer(f).writerow([p["timestamp"], p["metadata"]["name"], f"{use:.4f}"])


if __name__ == "__main__":
    cpu, ticks = Path(sys.argv[1]).with_name("cpu.csv"), 0
    cpu.write_text("reading_time,pod,cores\n")
    cmd = ["kubectl", "-n", "pilot", "get", "pods", "-l", "app=app", "-o", "json"]
    with open(sys.argv[1], "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["epoch", "ready_v1", "ready_v2", "allocated_pods"])
        while True:
            now = time.time()
            got = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if got.returncode == 0:
                out.writerow([f"{now:.2f}", *count(json.loads(got.stdout)["items"])])
                f.flush()
            if ticks % 5 == 0:
                log_cpu(cpu)
            ticks += 1
            time.sleep(max(0, 1 - (time.time() - now)))
