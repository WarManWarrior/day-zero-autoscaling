"""How much less work a shop pod does when more pods run, and why. Plan: docs/PRACTICE_RUNS.md. A measurement, never a result.

  python3 capacity.py run       about 30 minutes on an idle machine; writes trials/capacity/. Needs what shop_study.py needs. A finished step isn't repeated
  python3 capacity.py report    tables from the finished steps, and costs.json with `cpu_factor` as trials/capacity/costs.json
"""
import json
import math
import subprocess
import sys
import time

import shop_study as study
from shop_study import HERE, USERS, kubectl, manifests, say

OUT, SECONDS = HERE / "trials/capacity", 90
FULL = 0.8                                              # pods are given this share of the work they carry by costs.json
SHOP = [(f"shop-{u}", u, None, 0, 1) for u in (150, 300, 600)]               # name, users, storefront pods, cores burned, CPU size of the storefront's pods
CAUSE = [(f"burn-{b}", 300, 2, b, 1) for b in (0, 2, 4)]                     # burn-0 repeats shop-300, which shows the noise. The same pods and users; only the rest of the machine gets busier
TOP_UP = [(f"size-{x}", 150 * x, 1, 0, x) for x in (1, 2)]                   # size-1 repeats shop-150. Does a pod with twice the CPU carry twice the users?
STEPS = SHOP + CAUSE + TOP_UP


def pods_for(costs, users):
    """Pods for steady users with every pod `FULL`, by the measured costs."""
    mix = study.path_shares()
    need = {s: users / 3 * sum(x * c["cpu_seconds"][manifests.backend("storefront", p)] for p, x in mix.items()) / c["pod_cores"] for s, c in costs.items()}
    return {s: max(1, min(study.MAX_PODS, math.ceil(n / FULL - 1e-9))) for s, n in need.items()}


def burn(cores):
    """Pods that keep this many processors busy and do nothing else."""
    kubectl("-n", "shop", "delete", "deploy", "burn", "--ignore-not-found", "--wait")
    if cores:
        box = {"name": "burn", "image": "shop:1", "imagePullPolicy": "Never", "command": ["python", "-c", "while True: pass"],
               "resources": {"requests": {"cpu": "50m"}, "limits": {"cpu": "1"}}}
        kubectl("apply", "-f", "-", give=json.dumps({"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "burn", "namespace": "shop"}, "spec": {
            "replicas": cores, "selector": {"matchLabels": {"app": "burn"}}, "template": {"metadata": {"labels": {"app": "burn"}},
                                                                                         "spec": {"terminationGracePeriodSeconds": 1, "containers": [box]}}}}))
        kubectl("-n", "shop", "rollout", "status", "deploy/burn", "--timeout=120s")


def resize(size, cores):
    """Give the storefront's pods `size` times their CPU without a restart, as the autoscaler does."""
    for pod in json.loads(kubectl("-n", "shop", "get", "pods", "-l", "app=storefront", "-o", "json"))["items"]:
        box = {"name": pod["spec"]["containers"][0]["name"], "resources": {"limits": {"cpu": f"{round(1000 * cores * size)}m"}}}
        kubectl("-n", "shop", "patch", "pod", pod["metadata"]["name"], "--subresource", "resize", "--patch", json.dumps({"spec": {"containers": [box]}}))


def step(name, users, front, burned, size, costs):
    import measure
    pods = pods_for(costs, users) | ({"storefront": front} if front else {})
    for s, n in pods.items():
        kubectl("-n", "shop", "scale", f"deploy/{s}", f"--replicas={n}")
    for s in pods:
        kubectl("-n", "shop", "rollout", "status", f"deploy/{s}", "--timeout=300s")
    burn(burned)
    resize(size, costs["storefront"]["pod_cores"])
    time.sleep(25)                                      # pods on their way out must be gone
    load = subprocess.Popen(
        ["docker", "run", "--rm", "--name", "pilot-k6", "--network", study.NETWORK, "--cpuset-cpus", study.LOAD_CPUS, "-v", f"{HERE.parent}/load.js:/load.js:ro",
         "grafana/k6:2.4.0", "run", "--quiet", "--no-usage-report", "-e", f"URL=http://{study.NODE}:30080", "-e", f"USERS={users}", "-e", "RAMP=20s",
         "-e", f"HOLD={SECONDS + 30}s", "-e", "OUT=/tmp", "/load.js"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(35)
    before, cpu = study.answered(), measure.read_all(list(costs))
    time.sleep(SECONDS)
    after, end = study.answered(), measure.read_all(list(costs))
    load.wait()
    took = {s: end[s][1] - cpu[s][1] for s in costs}
    return {"step": name, "users": users, "burned": burned, "size": size, "pods": pods, "seconds": took, "cpu": {s: end[s][0] - cpu[s][0] for s in costs},
            "answered": {r: after[r] - before.get(r, 0) for r in after}, "started": time.strftime("%FT%T%z"), "commit": study.sh("git", "rev-parse", "HEAD").strip()}


def idle_use(costs):
    """Processors each service's one pod uses without any users."""
    import measure
    first = measure.read_all(list(costs))
    time.sleep(20)
    return {s: (b - first[s][0]) / (t - first[s][1]) for s, (b, t) in measure.read_all(list(costs)).items()}


def per_request(row, service, costs, alone):
    """CPU really used / CPU that costs.json explains by the requests this service answered. None if it had too little to do."""
    explained = sum(n * alone[service].get(r, 0) for r, n in row["answered"].items()) * costs[service].get("loaded_factor", 1.0)
    used = row["cpu"][service] - row["idle"][service] * row["pods"][service] * row["seconds"][service]
    return used / explained if explained > 0.05 * row["seconds"][service] * costs[service]["pod_cores"] else None


def cpu_factor(rows, service, costs, alone):
    """[[pods, times costs.json]] from the steps where the whole shop grows. Never falls, because a small dip is noise and would mean fewer pods."""
    out, worst = [], 1.0
    for row in sorted((r for r in rows if r["step"].startswith("shop-")), key=lambda r: r["users"]):
        f = per_request(row, service, costs, alone)
        if f:
            worst = max(worst, f)
            out = [x for x in out if x[0] != row["pods"][service]] + [[row["pods"][service], round(worst, 3)]]
    return out or [[1, 1.0]]


def report():
    costs = json.loads(study.COSTS.read_text())
    alone = {s: json.loads((HERE.parent / f"out/costs/{s}.json").read_text())["cpu_seconds"] for s in costs}
    rows = [json.loads(p.read_text()) for p in sorted(OUT.glob("step-*.json"))]
    print("A MEASUREMENT ON THE SHOP, NOT A RESULT. CPU per request, as a multiple of costs.json (pods)")
    for s in costs:
        cells = [(r["step"], per_request(r, s, costs, alone), r["pods"][s]) for r in rows]
        print(f"{s:16s}" + "  ".join(f"{n} {f:.2f} ({p})" if f else f"{n} - ({p})" for n, f, p in cells))
    for r in rows:
        front = sum(n for b, n in r["answered"].items() if b.startswith("r_storefront_")) / r["seconds"]["storefront"]
        busy = r["cpu"]["storefront"] / r["seconds"]["storefront"] / r["pods"]["storefront"] / costs["storefront"]["pod_cores"] / r["size"]
        print(f"{r['step']:9s} front door answered {front:6.1f}/s with {r['pods']['storefront']} pods, {busy:.0%} busy")
    if {n for n, *_ in SHOP} <= {r["step"] for r in rows}:
        (OUT / "costs.json").write_text(json.dumps({s: {**c, "cpu_factor": cpu_factor(rows, s, costs, alone)} for s, c in costs.items()}, indent=1))
        say(f"wrote {OUT / 'costs.json'}")


def main():
    if sys.argv[1:] == ["run"]:
        import fcntl
        with open("/tmp/pilot-run.lock", "w") as lock:  # shared with the pilot and tune.py: never two at once
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            OUT.mkdir(parents=True, exist_ok=True)
            costs = json.loads(study.COSTS.read_text())
            study.deploy()
            time.sleep(20)
            idle = idle_use(costs)
            for name, *how in STEPS:
                path = OUT / f"step-{name}.json"
                if not path.exists():
                    say(name)
                    path.write_text(json.dumps({**step(name, *how, costs), "idle": idle}, indent=1))
            burn(0)
    elif sys.argv[1:] != ["report"]:
        raise SystemExit(__doc__)
    report()


if __name__ == "__main__":
    main()
