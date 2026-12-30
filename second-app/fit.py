"""Does Train Ticket stay up on this machine with 600 passengers, and which mix of actions fits in its memory? A check, not a result.

  python3 fit.py            both mixes, about 45 minutes. Writes fit/<time>/. Interrupt it at any time and start again

Our autoscaler (`steady`) decides the copies, at most 4 for a service. No other autoscaler is tried here, so nothing can be compared. Needs
the pilot's k3d cluster and the pilot-controllers image. It removes the shop from the cluster first, because both use the same ports.
"""
import fcntl
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "shop/study")]
import shop_study as shop  # noqa: E402

import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("tickets", HERE / "manifests.py")        # the shop has a manifests.py too
tickets = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tickets)

USERS, MIXES, PATTERN = 600, ["draft", "searches"], HERE.parent / "shop/study/patterns/launch-6.json"
kubectl, say, sh = shop.kubectl, shop.say, shop.sh


def install():
    for namespace in ("shop", tickets.NAMESPACE):
        kubectl("delete", "namespace", namespace, "--ignore-not-found", "--wait")
    kubectl("apply", "-f", "-", give=json.dumps({"apiVersion": "v1", "kind": "List", "items": list(tickets.items())}))
    for name in ["mysql", "rabbitmq", *(f"ts-{s}-service" for s in tickets.SERVICES), "haproxy"]:
        kubectl("-n", tickets.NAMESPACE, "rollout", "status", f"deploy/{name}", "--timeout=900s")


def memory():
    """MB in use: (everything Docker's machine runs, what is still free there)."""
    m = {k: int(v) / 1024 for k, v in re.findall(r"(\w+):\s+(\d+) kB", sh("docker", "exec", shop.NODE, "cat", "/proc/meminfo"))}
    return round(m["MemTotal"] - m["MemAvailable"]), round(m["MemAvailable"])


def pods():
    """(copies ready of each service, restarts, kills for lack of memory)."""
    ready, restarts, killed = {}, 0, 0
    for p in json.loads(kubectl("-n", tickets.NAMESPACE, "get", "pods", "-o", "json"))["items"]:
        app = p["metadata"]["labels"].get("app")
        for c in p["status"].get("containerStatuses", []):
            ready[app] = ready.get(app, 0) + bool(c["ready"])
            restarts += c["restartCount"]
            killed += c.get("lastState", {}).get("terminated", {}).get("reason") == "OOMKilled"
    return ready, restarts, killed


def one(out, mix):
    out.mkdir(parents=True)
    out.chmod(0o777)
    install()
    time.sleep(60)
    say(f"{mix}: at rest {memory()} MB used, free")
    (HERE / ".kube").mkdir(mode=0o700, exist_ok=True)
    (HERE / ".kube/config").write_text(re.sub(r"server: .*", f"server: https://{shop.NODE}:6443", sh("k3d", "kubeconfig", "get", "pilot")))
    sh("docker", "rm", "-f", "pilot-scaler", "pilot-k6", check=False)
    sh("docker", "run", "-d", "--name", "pilot-scaler", "--network", shop.NETWORK, "--cpuset-cpus", shop.SCALER_CPUS, "-v", f"{HERE}/.kube:/kube:ro",
       "-v", f"{HERE}/costs.json:/costs.json:ro", "-v", f"{HERE.parent}/shop/study:/study:ro", "-v", f"{shop.KIT}/controllers:/code:ro",
       "-e", "PYTHONPATH=/code", "-e", "PYTHONDONTWRITEBYTECODE=1", "pilot-controllers", "python", "/study/scaler.py", "steady", "--costs", "/costs.json",
       "--max-pods", "4", "--metrics-url", f"http://{shop.NODE}:30404/metrics", "--namespace", tickets.NAMESPACE, "--front-door", "r_door_")
    with (out / "k6.log").open("w") as log, (out / "watch.jsonl").open("w") as watch:
        load = subprocess.Popen(
            ["docker", "run", "--rm", "--name", "pilot-k6", "--network", shop.NETWORK, "--cpuset-cpus", shop.LOAD_CPUS, "-v", f"{HERE}/load.js:/load.js:ro",
             "-v", f"{PATTERN}:/pattern.json:ro", "-v", f"{out}:/out", "grafana/k6:2.4.0", "run", "--quiet", "--no-usage-report",
             "-e", f"URL=http://{shop.NODE}:30080", "-e", "PATTERN=/pattern.json", "-e", f"USERS={USERS}", "-e", f"MIX={mix}", "-e", "OUT=/out", "/load.js"],
            stdout=log, stderr=log)
        rows = []
        while load.poll() is None:
            try:
                rows.append({"time": time.time(), "memory": memory(), "pods": pods()})
                watch.write(json.dumps(rows[-1]) + "\n")
                watch.flush()
            except (subprocess.CalledProcessError, KeyError, ValueError) as e:
                say(f"no reading: {e}")
            time.sleep(5)
    (out / "scaler.log").write_text(subprocess.run(["docker", "logs", "pilot-scaler"], capture_output=True, text=True, check=False).stdout)
    (out / "events.txt").write_text(kubectl("-n", tickets.NAMESPACE, "get", "events", "--sort-by=.lastTimestamp", check=False))
    sh("docker", "rm", "-f", "pilot-scaler", check=False)
    most = {s: max(r["pods"][0].get(s, 0) for r in rows) for s in rows[-1]["pods"][0]}
    found = {"mix": mix, "users": USERS, "most_memory_mb": max(r["memory"][0] for r in rows), "least_free_mb": min(r["memory"][1] for r in rows),
             "restarts": rows[-1]["pods"][1], "killed_for_memory": rows[-1]["pods"][2], "scaled": {s: n for s, n in most.items() if n > 1}}
    (out / "found.json").write_text(json.dumps(found, indent=1))
    say(json.dumps(found))
    print((out / "k6.log").read_text()[-1200:])


def main():
    if len(sys.argv) > 1:
        raise SystemExit(__doc__)
    with open("/tmp/pilot-run.lock", "w") as lock:      # shared with the pilot and the shop: never two at once
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        base = HERE / "fit" / time.strftime("%Y%m%d-%H%M")
        for mix in MIXES:
            one(base / mix, mix)


if __name__ == "__main__":
    main()
