"""Log pod state once a second, independently of every autoscaler. usage: recorder.py OUT.csv"""
import csv
import json
import subprocess
import sys
import time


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


if __name__ == "__main__":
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
            time.sleep(max(0, 1 - (time.time() - now)))
