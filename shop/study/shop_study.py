"""First launch of the 12-service shop with 600 users following real Azure patterns (docs/REAL_TRAFFIC.md). Early results, nothing is tuned.

  python3 shop_study.py costs          with the shop running and idle: costs.json from measure.py's output, and calls per action
  python3 shop_study.py loaded         then: corrects costs.json to what a request costs in a pod under the full load
  python3 shop_study.py trial ARM N    one trial run of pattern N, kept in trials/ and never judged. ARM can be "fixed"
  python3 shop_study.py run            all 25 runs; safe to restart, finished ones are never repeated
  python3 shop_study.py judge          only when all 25 are done
  python3 shop_study.py graphs         the same; needs matplotlib. Writes to pilot/results/real-traffic-shop/
Run it from this folder, with the k3d cluster "pilot", KEDA, and the images shop:1 and pilot-controllers.
"""
import csv
import fcntl
import json
import math
import os
import random
import re
import shutil
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "pilot"
sys.path[:0] = [str(HERE.parent), str(KIT), str(KIT / "controllers")]
import judge  # noqa: E402  (the pilot's limits and verdict)
import manifests  # noqa: E402
from day_zero import DayZeroPolicy, LaunchPlan, ReplicaLimits, RouteCosts, cores, megabytes, parse_answered, parse_arrivals  # noqa: E402

ARMS, PATTERNS, USERS = ["ours", "reactive_costs", "hpa_rate", "hpa_cpu", "prophet"], [1, 2, 3, 4, 5], 600
MAX_PODS, WINDOW, BIN = 8, 600, 5
POOR_SHARE, POOR_LEAST = 0.05, 2                        # five seconds are poor if more than this share of one kind's requests was, and
KINDS = "light", "login", "heavy"                       # at least two: one slow request among a few photos is chance
ON_TIME = "on_time", "on_time_blind", "on_time_half", "on_time_double", "on_time_now"              # docs/NEW_IDEAS.md
NEEDS_PEAK = "planned", "elastic", "seeded", "seeded_alone", "top_up_only", *ON_TIME        # autoscalers that are told how many users to expect
HPA_CPU, HPA_RATE = 0.80, 0.75                          # shares of one pod: the pilot's tuned settings
NODE, NETWORK = "k3d-pilot-server-0", "k3d-pilot"
LOAD_CPUS, SCALER_CPUS = os.environ.get("LOAD_CPUS", "10-11"), os.environ.get("SCALER_CPUS", "12-13")      # apart: 12 Prophets are busy
COSTS, STATE = HERE / "costs.json", HERE / "order.json"
SLOWDOWN = HERE / "trials/capacity/costs.json"
RESULTS = KIT / "results/real-traffic-shop"
# load.js's actions and shares: action -> front-door paths it asks for
ACTIONS = {"home": ["/"], "shelf": ["/"], "currency": ["/currency"], "product": ["/product"], "search": ["/search"], "add": ["/cart/add"],
           "cart": ["/cart"], "checkout": ["/cart/add", "/checkout"], "login": ["/login"], "photo": ["/photo"], "report": ["/report"]}


def say(text):
    print(time.strftime("%F %T"), text, flush=True)


def sh(*cmd, give=None, check=True):
    """No command may hang for ever: then neither `stop` nor --until would ever be looked at."""
    return subprocess.run(cmd, input=give, capture_output=True, text=True, check=check, timeout=900).stdout


def kubectl(*args, **how):
    return sh("kubectl", *args, **how)


def shares():
    """The mixed actions, read from load.js so that there is one list."""
    text = re.search(r"mixed: \{(.*?)\}", (HERE.parent / "load.js").read_text())[1]
    mix = {k.strip(): float(v) for k, v in (x.split(":") for x in text.split(","))}
    return {k: v / sum(mix.values()) for k, v in mix.items()}


def path_shares():
    out = {}
    for action, share in shares().items():
        for path in ACTIONS[action]:
            out[path] = out.get(path, 0) + share
    return out


def counts():
    """Requests that reached each backend so far, from HAProxy."""
    import urllib.request
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://localhost:30404/metrics", timeout=5) as r:
        return parse_arrivals(r.read().decode())


def make_costs(measured=HERE.parent / "out"):
    """What each front-door action costs in every service, and how many calls it makes to that service."""
    import measure
    calls = {}
    for path in manifests.SERVICES["storefront"][2]:
        method, values = measure.INPUTS.get(path, ("GET", {}))
        measure.fill_cart("http://localhost:30081", "calls")
        before = counts()
        measure.send("http://localhost:30080", path, method, values, method == "POST", "calls")
        time.sleep(0.5)
        after = counts()
        calls[path] = {s: sum(after[b] - before[b] for b in after if b.startswith(f"r_{s}_")) for s in manifests.SERVICES}
    rows = list(csv.DictReader((measured / "paths.csv").open()))
    COSTS.write_text(json.dumps(combine(rows, calls, {s: startup(s) for s in manifests.SERVICES}), indent=1))


def startup(service):
    """Seconds one pod takes to start with nothing else starting, as in the pilot's sandbox."""
    from datetime import datetime
    kubectl("-n", "shop", "rollout", "restart", f"deploy/{service}")
    kubectl("-n", "shop", "rollout", "status", f"deploy/{service}", "--timeout=300s")
    pods = json.loads(kubectl("-n", "shop", "get", "pods", "-l", f"app={service}", "-o", "json"))["items"]
    pod = max(pods, key=lambda p: p["metadata"]["creationTimestamp"])
    ready = next(c["lastTransitionTime"] for c in pod["status"]["conditions"] if c["type"] == "Ready")
    return (datetime.fromisoformat(ready) - datetime.fromisoformat(pod["metadata"]["creationTimestamp"])).total_seconds()


def combine(rows, calls, startups):
    """An action that never calls a service costs it nothing: what measure.py shows there is background noise."""
    out, mix = {}, path_shares()
    for s, (cpu, _, _) in manifests.SERVICES.items():
        cost = {r["action"]: max(float(r[s]), 0.001) / 1000 if calls[r["action"]][s] else 1e-9 for r in rows}
        work = sum(share * cost[p] for p, share in mix.items())
        reach = sum(share * calls[p][s] for p, share in mix.items())
        out[s] = {"cpu_seconds": {manifests.backend("storefront", p): c for p, c in cost.items()}, "pod_cores": cpu / 1000,
                  "startup_seconds": startups[s], "calls_per_action": {p: calls[p][s] for p in cost},
                  "cpu_per_own_request": work / reach if reach else None}
    return out


def answered():
    """Requests each backend has answered properly. Those that HAProxy turned away used no CPU in a pod."""
    return parse_answered(sh("docker", "exec", NODE, "wget", "-qO-", "http://localhost:30404/metrics"))     # from inside: not every cluster maps this port to the machine


def idle_use(services):
    """Processors each service's one pod uses without any users."""
    import measure
    first = measure.read_all(services)
    time.sleep(20)
    return {s: (b - first[s][0]) / (t - first[s][1]) for s, (b, t) in measure.read_all(services).items()}


def users_to_fill(pods, most):
    """Users who keep one pod about 85% busy, if `most` users would keep this many pods busy by the costs measured alone.
    1.4 is what a busy storefront pod was seen to add. Overfilling the pod would count the CPU of failed pages against the good ones."""
    return min(most, round(most * 0.85 / (1.4 * pods)))


def loaded_costs(users=USERS, seconds=90):
    """A request costs more in a busy pod than alone. Load the shop with steady users, one nearly full pod for the service being measured
    and plenty for the others, and multiply that service's costs by CPU really used / CPU the costs from measure.py explain."""
    import measure
    costs = json.loads(COSTS.read_text())
    if any("loaded_factor" in c for c in costs.values()):
        raise SystemExit("costs.json is already corrected; make it again with `costs` first")
    alone = {s: json.loads((HERE.parent / f"out/costs/{s}.json").read_text())["cpu_seconds"] for s in costs}
    need = {s: users / 3 * sum(share * c["cpu_seconds"][manifests.backend("storefront", p)] for p, share in path_shares().items()) / c["pod_cores"]
            for s, c in costs.items()}                  # pods kept busy at the peak, by the costs from measure.py
    busy = [s for s in costs if need[s] > 0.25]         # the others never fill one pod, so they keep one throughout
    used, explained = dict.fromkeys(costs, 0.0), dict.fromkeys(costs, 0.0)
    deploy()
    time.sleep(20)
    watched = list(costs)
    idle = idle_use(watched)
    for service in busy:
        for s in busy:
            kubectl("-n", "shop", "scale", f"deploy/{s}", f"--replicas={1 if s == service else int(need[s] / 0.4) + 1}")
        for s in busy:
            kubectl("-n", "shop", "rollout", "status", f"deploy/{s}", "--timeout=300s")
        time.sleep(25)                                  # pods on their way out must be gone
        count = [service, *(s for s in costs if s not in busy)]
        load = subprocess.Popen(
            ["docker", "run", "--rm", "--name", "pilot-k6", "--network", NETWORK, "--cpuset-cpus", LOAD_CPUS, "-v", f"{HERE.parent}/load.js:/load.js:ro",
             "grafana/k6:2.4.0", "run", "--quiet", "--no-usage-report", "-e", f"URL=http://{NODE}:30080", "-e", f"USERS={users_to_fill(need[service], users)}", "-e", "RAMP=10s",
             "-e", f"HOLD={seconds + 20}s", "-e", "OUT=/tmp", "/load.js"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(20)
        before, cpu = answered(), measure.read_all(count)
        time.sleep(seconds)
        after, end = answered(), measure.read_all(count)
        load.wait()
        for s in count:
            took = end[s][1] - cpu[s][1]
            used[s] += end[s][0] - cpu[s][0] - idle[s] * took
            explained[s] += sum((after[r] - before.get(r, 0)) * c for r, c in alone[s].items() if r in after)
        say(f"{service}: with {users_to_fill(need[service], users)} users its pod was {(end[service][0] - cpu[service][0]) / took / costs[service]['pod_cores']:.0%} busy, "
            f"factor {used[service] / explained[service]:.2f}")
    COSTS.write_text(json.dumps({s: correct(c, used[s] / explained[s]) for s, c in costs.items()}, indent=1))
    say(str({s: round(used[s] / explained[s], 2) for s in costs}))


def correct(costs, factor):
    return {**costs, "cpu_seconds": {r: c * factor for r, c in costs["cpu_seconds"].items()},
            "cpu_per_own_request": costs["cpu_per_own_request"] * factor, "loaded_factor": round(factor, 3)}


def peak_rates():
    """Requests/s to expect of each kind with all users there: each does something every 3 s. What `planned` is told before launch."""
    return {manifests.backend("storefront", p): share * USERS / 3 for p, share in path_shares().items()}


def rate_target(costs, share=HPA_RATE):
    """Requests/s one pod may get: the pilot's 75% of what a pod carries, worked out from the measured costs."""
    return share * costs["pod_cores"] / costs["cpu_per_own_request"]


def scalers(arm, costs, share=None):
    """The Kubernetes objects of the two ordinary autoscalers, one per service, with the pilot's behaviour. `share`: another target than the pilot's."""
    top_up = arm.endswith("_topup")             # with the pods `seeded` launches with
    plan, arm = arm.endswith(("_plan", "_topup")), arm.removesuffix("_plan").removesuffix("_topup")
    share = share or {"hpa_cpu": HPA_CPU, "hpa_rate": HPA_RATE}[arm]
    behaviour = {"scaleUp": {"stabilizationWindowSeconds": 0, "policies": [{"type": "Pods", "value": 12, "periodSeconds": 5}]},
                 "scaleDown": {"stabilizationWindowSeconds": 60, "policies": [{"type": "Percent", "value": 100, "periodSeconds": 5}]}}
    for s, c in costs.items():
        least = 1
        if plan:            # the smallest number of pods our launch plan gives an idle service, and nothing else of our method
            priced = RouteCosts(c["cpu_seconds"], c["pod_cores"], c["startup_seconds"], tuple((n, f) for n, f in c.get("cpu_factor", [[1, 1.0]])))
            ours = LaunchPlan(peak_rates(), share=0.6)
            if top_up:
                policy = DayZeroPolicy.seeded(priced, peak_rates(), limits=ReplicaLimits(n_max=MAX_PODS))
                ours, priced = policy.plan, policy.costs
            least = min(MAX_PODS, math.ceil(ours.pods({}, c["startup_seconds"] + 5, priced, MAX_PODS) - 1e-9))
        meta, ref = {"name": s, "namespace": "shop"}, {"apiVersion": "apps/v1", "kind": "Deployment", "name": s}
        if arm == "hpa_cpu":
            # An amount, not a percentage: percentages are of the CPU a pod requests, which is set low here (see deploy).
            target = {"type": "AverageValue", "averageValue": f"{round(1000 * share * c['pod_cores'])}m"}
            yield {"apiVersion": "autoscaling/v2", "kind": "HorizontalPodAutoscaler", "metadata": meta, "spec": {
                "scaleTargetRef": ref, "minReplicas": least, "maxReplicas": MAX_PODS, "behavior": behaviour,
                "metrics": [{"type": "Resource", "resource": {"name": "cpu", "target": target}}]}}
        else:
            yield {"apiVersion": "keda.sh/v1alpha1", "kind": "ScaledObject", "metadata": meta, "spec": {
                "scaleTargetRef": {"name": s}, "minReplicaCount": least, "maxReplicaCount": MAX_PODS, "pollingInterval": 5,
                "advanced": {"horizontalPodAutoscalerConfig": {"behavior": behaviour}},
                "triggers": [{"type": "prometheus", "metricType": "AverageValue", "metadata": {
                    "serverAddress": "http://prometheus.shop.svc.cluster.local:9090", "threshold": f"{rate_target(c, share):.3f}",
                    "query": f'sum(rate(haproxy_backend_sessions_total{{proxy=~"r_{s}_.*"}}[15s]))'}}]}}


def deploy():
    kubectl("delete", "namespace", "shop", "--ignore-not-found", "--wait")
    items = list(manifests.items())
    for i in items:
        if i["kind"] == "Deployment" and i["metadata"]["name"] in manifests.SERVICES:
            # Requests only decide whether a pod fits on this one node. Limits, which hold every pod to its CPU, stay.
            i["spec"]["template"]["spec"]["containers"][0]["resources"]["requests"] = {"cpu": "50m", "memory": "96Mi"}
    kubectl("apply", "-f", "-", give=json.dumps({"apiVersion": "v1", "kind": "List", "items": items}))
    kubectl("apply", "-f", "-", give=re.sub(r"namespace: pilot\b", "namespace: shop", (KIT / "k8s/prometheus.yaml").read_text())
            .replace(".pilot.svc", ".shop.svc"))
    for d in [*manifests.SERVICES, "redis", "haproxy", "prometheus"]:
        kubectl("-n", "shop", "rollout", "status", f"deploy/{d}", "--timeout=300s")


def start(arm, out, costs, setting=None):
    if arm == "fixed":                      # enough for the peak at half load, or filled to `setting`: shows what the shop does when nothing is short
        for s, c in costs.items():
            peak = sum(share * c["cpu_seconds"][manifests.backend("storefront", p)] for p, share in path_shares().items()) * USERS / 3
            kubectl("-n", "shop", "scale", f"deploy/{s}", f"--replicas={min(MAX_PODS, int(peak / ((setting or 0.5) * c['pod_cores'])) + 1)}")
        for s in costs:
            kubectl("-n", "shop", "rollout", "status", f"deploy/{s}", "--timeout=300s")
    elif arm.startswith("hpa_"):
        kubectl("apply", "-f", "-", give=json.dumps({"apiVersion": "v1", "kind": "List", "items": list(scalers(arm, costs, setting))}))
    if arm.endswith("_topup") or not arm.startswith(("hpa_", "fixed")):
        ours, setting = ("top_up_only", None) if arm.endswith("_topup") else (arm, setting)
        (HERE / ".kube").mkdir(mode=0o700, exist_ok=True)
        config = re.sub(r"server: .*", f"server: https://{NODE}:6443", sh("k3d", "kubeconfig", "get", "pilot"))
        (HERE / ".kube/config").write_text(config)
        sh("docker", "run", "-d", "--name", "pilot-scaler", "--network", NETWORK, "--cpuset-cpus", SCALER_CPUS, "-v", f"{HERE}/.kube:/kube:ro",
           "-v", f"{out}:/out", "-v", f"{HERE}:/study:ro", "-v", f"{KIT}/controllers:/code:ro", "-e", "PYTHONPATH=/code", "-e", "PYTHONDONTWRITEBYTECODE=1",
           "pilot-controllers", "python", "/study/scaler.py", ours, "--costs", "/out/costs.json", "--max-pods", str(MAX_PODS),
           "--metrics-url", f"http://{NODE}:30404/metrics", "--namespace", "shop", "--front-door", "r_storefront_", *(["--target", str(setting)] if setting else []),
           *(["--peak-rates", "/out/peak.json"] if ours in NEEDS_PEAK else []))


def record(path, stop):
    """Once a second, per service: pods holding CPU, ready pods (for the graphs), and the CPU all of them may use, which a top-up changes."""
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["epoch", *(f"{s}_{k}" for s in manifests.SERVICES for k in ("held", "ready", "millicores"))])
        while not stop.is_set():
            now = time.time()
            try:
                pods = json.loads(kubectl("-n", "shop", "get", "pods", "-o", "json"))["items"]
                out.writerow([f"{now:.2f}", *(n for s in manifests.SERVICES for n in tally(pods, s))])
                f.flush()
            except (subprocess.SubprocessError, ValueError):
                pass
            stop.wait(max(0, 1 - (time.time() - now)))


def record_use(path, stop, every=5):
    """CPU and memory each pod really uses, whenever the metrics API has a new reading (about every 15 s). Reported, never judged."""
    seen = set()
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["reading_time", "service", "pod", "cores", "memory_mb"])
        while not stop.wait(every):
            try:
                items = json.loads(kubectl("get", "--raw", "/apis/metrics.k8s.io/v1beta1/namespaces/shop/pods"))["items"]
            except (subprocess.SubprocessError, ValueError):
                continue
            for row in use_rows(items):
                if row[:3] not in seen:
                    seen.add(row[:3])
                    out.writerow(row)
            f.flush()


def working(items):
    """How many of these Kubernetes autoscalers can read what they scale on."""
    return sum(any(c["type"] == "ScalingActive" and c["status"] == "True" for c in h["status"].get("conditions", [])) for h in items)


def record_hpa(path, stop, every=5):
    """How many Kubernetes autoscalers work, all through the run: broken() sees only the end. For every autoscaler, so that none gets extra load."""
    with path.open("w") as f:
        f.write("time,working\n")
        while not stop.wait(every):
            try:
                f.write(f"{time.time():.1f},{working(json.loads(kubectl('-n', 'shop', 'get', 'hpa', '-o', 'json'))['items'])}\n")
                f.flush()
            except (subprocess.SubprocessError, ValueError):
                pass


def use_rows(items):
    return [(i["timestamp"], i["metadata"].get("labels", {}).get("app", ""), i["metadata"]["name"],
             round(sum(cores(c["usage"]["cpu"]) for c in i["containers"]), 4),
             round(sum(megabytes(c["usage"]["memory"]) for c in i["containers"]), 1)) for i in items]


def tally(pods, service):
    mine = [p for p in pods if p["metadata"]["labels"].get("app") == service and p["status"].get("phase") not in ("Succeeded", "Failed")]
    ready = [p for p in mine if "deletionTimestamp" not in p["metadata"]
             and any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]
    return len(mine), len(ready), sum(map(millicores, mine))


def millicores(pod):
    """The larger of the CPU limit asked for and the one in force, so that CPU not yet given back still counts."""
    asked = pod["spec"]["containers"][0]["resources"]["limits"]["cpu"]
    now = [c.get("resources", {}).get("limits", {}).get("cpu") for c in pod["status"].get("containerStatuses", [])]
    return round(1000 * max(cores(x) for x in [asked, *now] if x))


def one_run(out, arm, pattern, setting=None):
    """`setting`: the share of a pod to fill, instead of the autoscaler's usual one. Only for trial runs (tune.py)."""
    import threading

    out.mkdir(parents=True)
    out.chmod(0o777)
    costs = json.loads(COSTS.read_text())
    if arm in ("elastic", "seeded") or arm.endswith("_topup"):
        # A pod of this shop is one Python process, which can't use more than one whole processor.
        costs = {s: {**c, "top_up": min(2.0, 1 / c["pod_cores"])} for s, c in costs.items()}
    if arm in ("elastic", "seeded", "seeded_alone", *ON_TIME) or arm.endswith("_topup"):
        if SLOWDOWN.exists():                           # how much more a request costs when more of the shop is running (capacity.py)
            slower = json.loads(SLOWDOWN.read_text())
            costs = {s: {**c, "cpu_factor": slower[s]["cpu_factor"]} for s, c in costs.items()}
    if arm in ON_TIME:              # seconds after which a user counts as badly served (shop/load.js)
        costs = {s: {**c, "accept": {r: 5.0 if r.endswith(("photo", "report")) else 1.0 for r in c["cpu_seconds"]}} for s, c in costs.items()}
    (out / "costs.json").write_text(json.dumps(costs))
    if arm in NEEDS_PEAK or arm.endswith(("_plan", "_topup")):
        (out / "peak.json").write_text(json.dumps(peak_rates()))
    judged = KIT / f"traces/launch-{pattern}.json"      # patterns 1 to 5; the others are for trials
    shutil.copy(judged if judged.exists() else HERE / f"patterns/launch-{pattern}.json", out / "pattern.json")
    sh("docker", "rm", "-f", "pilot-scaler", "pilot-k6", check=False)
    deploy()
    images = sh("docker", "image", "inspect", "-f", "{{.RepoTags}} {{.Id}}", "shop:1", "pilot-controllers", check=False)
    (out / "env.txt").write_text(f"{time.strftime('%FT%T%z')}\n{sh('git', 'rev-parse', 'HEAD')}{sh('git', 'describe', '--always', '--dirty')}{sh('uname', '-r')}{kubectl('version')}{images}"
                                 f"{Path('/proc/loadavg').read_text()}ARM={arm} PATTERN={pattern} SETTING={setting or "usual"} USERS={USERS} MAX_PODS={MAX_PODS}\n")
    stop = threading.Event()
    recorder = threading.Thread(target=record, args=(out / "pods.csv", stop))
    use = threading.Thread(target=record_use, args=(out / "use.csv", stop))
    hpa = threading.Thread(target=record_hpa, args=(out / "hpa.csv", stop))
    try:
        start(arm, out, costs, setting)
        time.sleep(60)                                  # as in the pilot: an idle minute, still without any traffic history
        recorder.start()
        use.start()
        hpa.start()
        k6 = subprocess.run(
            ["docker", "run", "--rm", "--name", "pilot-k6", "--network", NETWORK, "--cpuset-cpus", LOAD_CPUS, "-v", f"{HERE.parent}/load.js:/load.js:ro",
             "-v", f"{out}:/out", "grafana/k6:2.4.0", "run", "--quiet", "--no-usage-report", "-e", f"URL=http://{NODE}:30080", "-e", "PATTERN=/out/pattern.json",
             "-e", f"USERS={USERS}", "-e", f"SEED={pattern}", "-e", "OUT=/out", "/load.js"], capture_output=True, text=True, check=False, timeout=1500)
        (out / "k6.log").write_text(k6.stdout + k6.stderr)
        (out / "start.txt").write_text(re.search(r"START ([\d.]+)", k6.stdout + k6.stderr)[1])
        # k6 stops early when a pattern ends without users. Record and scale the full ten minutes for every pattern.
        time.sleep(max(0, float((out / "start.txt").read_text()) + WINDOW + 2 - time.time()))
        if k6.returncode:
            (out / "INVALID").write_text(f"k6 ended with code {k6.returncode}\n")
    finally:
        stop.set()
        for t in (recorder, use, hpa):
            if t.is_alive():
                t.join()
        for name in ("hpa", "events", "pods"):
            (out / f"{name}.json").write_text(kubectl("-n", "shop", "get", name, "-o", "json", check=False))
        (out / "scaler.log").write_text(subprocess.run(["docker", "logs", "pilot-scaler"], capture_output=True, text=True, check=False).stdout)
        sh("docker", "rm", "-f", "pilot-scaler", check=False)
    why = broken(out, arm)
    if why:
        (out / "INVALID").write_text(why + "\n")


def hpa_silence(out):
    """The longest time during the run, in seconds, in which not all Kubernetes autoscalers worked."""
    began = float((out / "start.txt").read_text())
    rows = [(float(r["time"]) - began, int(r["working"])) for r in csv.DictReader((out / "hpa.csv").open())]
    times = [0, *(t for t, n in rows if n == len(manifests.SERVICES) and 0 < t < WINDOW), WINDOW]
    return max(b - a for a, b in zip(times, times[1:]))


def broken(out, arm):
    """Why this run can't be judged, or None. The pilot's demand, for every service: still scaling at the end, never silent for a minute."""
    began = float((out / "start.txt").read_text())
    if arm.startswith("hpa_"):
        found = json.loads((out / "hpa.json").read_text())["items"]
        ok = working(found)
        if ok != len(manifests.SERVICES):
            return f"only {ok} of {len(manifests.SERVICES)} Kubernetes autoscalers had a working metric at the end"
        # Runs before 1 January 2027 have no such record. The practice runs of that day showed that it is right.
        if (out / "hpa.csv").exists() and (silent := hpa_silence(out)) > 60:
            return f"not all Kubernetes autoscalers worked for {silent:.0f} s during the run"
    if arm.endswith("_topup") or not arm.startswith(("hpa_", "fixed")):
        lines = [json.loads(x) for x in (out / "scaler.log").read_text().splitlines() if x.startswith("{")]
        done = [x["event"] for x in lines]
        if done.count("top_up_error") > 0.1 * (done.count("top_up_error") + done.count("top_up")):
            return f"{done.count('top_up_error')} changes of CPU failed, {done.count('top_up')} worked"
        if arm == "prophet" and done.count("tick_error") > 0.1 * done.count("decision"):       # its forecasts fail and it goes on as a plain CPU rule
            return f"{done.count('tick_error')} readings or forecasts failed, {done.count('decision')} decisions were made"
        for s in manifests.SERVICES:
            times = [0, *(x["time"] - began for x in lines if x["service"] == s and x["event"] == "decision" and 0 < x["time"] - began < WINDOW), WINDOW]
            gap = max(b - a for a, b in zip(times, times[1:]))
            if gap > 60:
                return f"the autoscaler of {s} made no decision for {gap:.0f} s"
    try:
        score(out)
    except (OSError, KeyError, ValueError, StopIteration) as e:
        return f"a record is missing: {type(e).__name__}: {e}"
    return None


def poor_seconds(out, kinds=None):
    """[True if poor] for each 5 seconds, for all kinds of request or only these. Poor: over 5% of the requests sent then failed or were slow (1 s; 5 s for photos and reports)."""
    metrics = json.loads((out / "k6-summary.json").read_text())["metrics"]
    knots = json.loads((out / "pattern.json").read_text())["knots"]
    top, result = max(r for _, r in knots), []
    for b in range(WINDOW // BIN):
        seen = {k: [metrics.get(f"{name}{{bin:{b},kind:{k}}}", {"values": {}})["values"].get("count", 0) for name in ("sent", "poor")] for k in KINDS}
        users = USERS * min(judge.line(knots, b * BIN), judge.line(knots, (b + 1) * BIN)) / top
        # No request at all while at least 20 users are about means that all of them are stuck waiting.
        stuck = users >= 20 and not any(sent for sent, _ in seen.values())
        result.append(stuck or any(poor >= POOR_LEAST and poor > POOR_SHARE * sent for sent, poor in (seen[k] for k in kinds or KINDS)))
    return result


def score(out):
    """(poor seconds, core-seconds of CPU set aside in all services)."""
    return BIN * sum(poor_seconds(out)), sum(held_cpu(out).values())


def held_cpu(out):
    """Core-seconds set aside in each service."""
    began, rows = float((out / "start.txt").read_text()), {}
    for r in csv.DictReader((out / "pods.csv").open()):
        rows[int(float(r["epoch"]) - began + 1000) - 1000] = r
    cores = dict.fromkeys(manifests.SERVICES, 0)
    for t in range(WINDOW):
        r = next(rows[t - k] for k in range(6) if t - k in rows)
        for s, (cpu, _, _) in manifests.SERVICES.items():
            # Runs before the top-up existed have no such column: every pod then had its usual CPU.
            cores[s] += int(r.get(f"{s}_millicores") or int(r[f"{s}_held"]) * cpu) / 1000
    return cores


def order():
    if not STATE.exists():
        rng, runs = random.Random(20261228), []
        for p in PATTERNS:
            block = [[a, p] for a in ARMS]
            rng.shuffle(block)
            runs += block
        STATE.write_text(json.dumps(runs))
        sh("git", "add", str(STATE), str(COSTS))
        sh("git", "commit", "-m", "Shop with real traffic: fix the costs and run order before the first run\n\nMade by shop_study.py.")
    return json.loads(STATE.read_text())


def run_all():
    todo = order()
    for n, (arm, pattern) in enumerate(todo, 1):
        out = HERE / "runs" / arm / str(pattern)
        for attempt in range(3):
            if (out / "done").exists():
                break
            if out.exists():
                keep = HERE / "discarded" / f"{int(time.time())}-{arm}-{pattern}"
                keep.parent.mkdir(exist_ok=True)
                shutil.move(out, keep)
                say(f"discarded an attempt; kept in {keep}")
            say(f"run {n} of {len(todo)}: {arm}, pattern {pattern}, attempt {attempt + 1}")
            try:
                one_run(out, arm, pattern)
            except (subprocess.SubprocessError, OSError, TypeError, ValueError) as e:
                (out / "INVALID").write_text(f"{type(e).__name__}: {e}\n{getattr(e, 'stderr', '')}")
            if (out / "INVALID").exists():
                say((out / "INVALID").read_text().strip())
                time.sleep(60)
                continue
            (out / "done").touch()
            time.sleep(60)
        else:
            raise SystemExit(f"STOPPED: {arm} on pattern {pattern} failed three times")
    say("ALL RUNS DONE")


def results():
    left = [r for r in order() if not (HERE / "runs" / r[0] / str(r[1]) / "done").exists()]
    if left:
        raise SystemExit(f"{len(left)} runs are still to be done; no comparison before then")
    return {a: [score(HERE / "runs" / a / str(p)) for p in PATTERNS] for a in ARMS}


def decide(data):
    """The pilot's limits. A pattern on which neither was ever poor counts for nobody, if ours won at least 3."""
    mean = {a: [st.mean(r[i] for r in v) for i in (0, 1)] for a, v in data.items()}
    best = min(judge.COUNTED, key=lambda a: mean[a][0])
    pairs = [(b[0], o[0]) for b, o in zip(data[best], data["ours"])]
    wins = sum(b > o for b, o in pairs)
    if wins >= 3:
        wins += sum(b == o == 0 for b, o in pairs)
    cut = 1 - mean["ours"][0] / mean[best][0] if mean[best][0] else 0
    saved, cpu = mean[best][0] - mean["ours"][0], mean["ours"][1] / mean[best][1]
    return mean, best, cut, saved, cpu, wins, "PASS" if judge.verdict(cut, saved, cpu, wins, len(pairs)) == "PASS" else "FAIL"


def report():
    data = results()
    mean, best, cut, saved, cpu, wins, verdict = decide(data)
    lines = [f"{'autoscaler':15s} {'poor s':>7s} {'core-s':>7s}   poor seconds on patterns 1 to 5"]
    lines += [f"{a:15s} {s:7.1f} {c:7.0f}   {[r[0] for r in data[a]]}" for a, (s, c) in sorted(mean.items(), key=lambda x: x[1][0])]
    lines += [f"best competitor {best}: {cut:.0%} fewer poor seconds ({saved:.0f} s), CPU x{cpu:.2f}, {wins} of 5 patterns -> {verdict}"]
    print("\n".join(lines))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "judge.txt").write_text("\n".join(lines) + "\n")
    with (RESULTS / "runs.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["autoscaler", "pattern", "poor_seconds", "cpu_core_seconds", "p95_ms", "failed_percent", "requests"])
        for a in ARMS:
            for p, (s, c) in zip(PATTERNS, data[a]):
                m = json.loads((HERE / "runs" / a / str(p) / "k6-summary.json").read_text())["metrics"]
                out.writerow([a, p, s, round(c), round(m["http_req_duration"]["values"]["p(95)"], 1),
                              round(100 * m["http_req_failed"]["values"]["rate"], 2), m["http_reqs"]["values"]["count"]])


def graphs():
    import plot
    import matplotlib.pyplot as plt

    data = results()
    names = {a: plot.NAMES[a] for a in ARMS}
    mean, best, *_ = decide(data)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True, layout="constrained")
    for i, label in enumerate((f"Seconds of poor service, of {WINDOW}", "CPU set aside, all services (core-seconds)")):
        values = {a: [r[i] for r in v] for a, v in data.items()}
        plot.dots(axes[i], names, values, ",.0f", limit=(None, judge.MAX_CPU * mean[best][1])[i])
        top = 1.12 * max(x for v in values.values() for x in v) or 1
        axes[i].set_xlim(-0.02 * top, top)
        axes[i].set_xlabel(label)
    note = "Dot: one of five Azure patterns. Black tick and number: mean. Early results: no autoscaler was tuned for the shop."
    fig.supxlabel(note, fontsize=8, color=plot.SOFT)
    plot.save(fig, RESULTS, "summary", "E-commerce shop, first launch, 600 users with real traffic patterns", "")

    # Where the CPU went: each service's share, ours against the best competitor.
    use = {a: {s: st.mean(held_cpu(HERE / "runs" / a / str(p))[s] for p in PATTERNS) for s in manifests.SERVICES} for a in ("ours", best)}
    ranked = sorted(manifests.SERVICES, key=lambda s: use["ours"][s])
    fig, ax = plt.subplots(figsize=(8, 4.6), layout="constrained")
    for y, s in enumerate(ranked):
        for a, shift, colour in (("ours", 0.2, plot.BLUE), (best, -0.2, plot.OTHER)):
            ax.barh(y + shift, use[a][s], height=0.36, color=colour, label=names[a] if y == 0 else None)
            ax.annotate(f" {use[a][s]:,.0f}", (use[a][s], y + shift), va="center", fontsize=8)
    ax.set_yticks(range(len(ranked)), [s.capitalize() for s in ranked], color=plot.INK)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("CPU set aside in one 10-minute run, mean of five (core-seconds)")
    ax.legend(loc="lower right")
    plot.save(fig, RESULTS, "cpu-by-service", "Where the CPU went: ours and the best competitor", "")

    fig, axes = plt.subplots(len(ARMS) + 1, len(PATTERNS), figsize=(14, 11), sharex=True, sharey="row", squeeze=False, layout="constrained")
    most = 0
    for col, p in enumerate(PATTERNS):
        for row, a in enumerate(ARMS, 1):
            run = HERE / "runs" / a / str(p)
            began, bad = float((run / "start.txt").read_text()), poor_seconds(run)
            rows = [(float(r["epoch"]) - began, sum(int(r[f"{s}_ready"]) for s in manifests.SERVICES)) for r in csv.DictReader((run / "pods.csv").open())]
            rows = [r for r in rows if 0 <= r[0] < WINDOW]
            ax = axes[row][col]
            for b, is_poor in enumerate(bad):
                if is_poor:
                    ax.axvspan(b * BIN, (b + 1) * BIN, color=plot.SHORT, linewidth=0)
            ax.step(*zip(*rows), where="post", color=plot.BLUE, linewidth=2)
            most = max(most, *(n for _, n in rows))
            ax.set_title(f"{BIN * sum(bad)} s poor", color=plot.SOFT)
            if col == 0:
                ax.set_ylabel(names[a].replace(", ", ",\n") + "\n(pods ready)", color=plot.INK)
        knots = json.loads((run / "pattern.json").read_text())["knots"]
        top = max(r for _, r in knots)
        axes[0][col].plot([t for t, _ in knots], [USERS * r / top for _, r in knots], color=plot.SOFT, linewidth=1.5)
        axes[0][col].set_title(f"Azure app {p}", fontweight="bold")
        axes[-1][col].set_xlabel("Seconds after launch")
    axes[0][0].set_ylabel("Users", color=plot.INK)
    for ax in axes[1:].flat:                            # one scale, so that the autoscalers can be compared
        ax.set_ylim(0, 1.05 * most)
    plot.save(fig, RESULTS, "over-time", "Every run: pods ready in all 12 services. Red: poor service", "")


def main():
    what, *rest = sys.argv[1:] or ["help"]
    if what in ("trial", "run"):
        global lock
        lock = open("/tmp/pilot-run.lock", "w")         # the pilot's lock: never two runs at once on this cluster
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if what == "trial":
        out = HERE / "trials" / f"{int(time.time())}-{rest[0]}-{rest[1]}"
        one_run(out, rest[0], int(rest[1]))
        print(out, (out / "INVALID").read_text() if (out / "INVALID").exists() else "valid", score(out))
        print((out / "k6.log").read_text()[-1500:])
    elif what in ("costs", "loaded", "run", "judge", "graphs"):
        {"costs": make_costs, "loaded": loaded_costs, "run": run_all, "judge": report, "graphs": graphs}[what]()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
