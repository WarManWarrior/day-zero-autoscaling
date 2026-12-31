"""Measure what each request costs, on a running shop with one pod per service and no other traffic.
Restart the pods first: Python keeps memory from earlier requests, which would hide what the next one needs.

  python3 measure.py                      every service
  python3 measure.py --service catalog    one service, for example after moving it to its second release

Sends one request at a time and reads each pod's own CPU counter and memory peak, so no autoscaler is involved. Writes to out/:
  paths.csv                for every shopper action, the CPU ms used in every service
  costs/<service>.json     CPU-seconds per request, in the format pilot/controllers/day_zero.py reads
  memory.csv               extra memory one request needs at its peak
Set KUBECTL if kubectl isn't on this machine, for example KUBECTL="docker exec k3s kubectl".
"""
import argparse
import csv
import json
import os
import shlex
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from manifests import NAMESPACE, SERVICES, backend

KUBECTL = shlex.split(os.getenv("KUBECTL", "kubectl"))
BASKET = "P0001:1,P0420:2,P1337:1"
# Inputs for each route: (method, form or query). Routes not named here are plain GETs.
INPUTS = {
    "/search": ("GET", {"q": "copper kettle"}), "/product": ("GET", {"id": "P0420"}),
    "/cart/add": ("POST", {"product": "P0420", "quantity": 1}), "/checkout": ("POST", {}), "/currency": ("POST", {"to": "EUR"}),
    "/login": ("POST", {"password": "demo-password"}), "/photo": ("POST", {"photo": 1}), "/report": ("GET", {"quarter": 1}),
    "/catalog/products": ("GET", {"ids": "P0001,P0420,P1337,P1999"}), "/catalog/search": ("GET", {"q": "copper kettle"}),
    "/currency/convert": ("GET", {"to": "EUR", "amounts": ",".join(["19.99"] * 12)}),
    "/cart/view": ("GET", {"shopper": "measure"}), "/cart/empty": ("POST", {"shopper": "nobody"}),
    "/recommendations/for": ("GET", {"products": "P0420"}), "/accounts/login": ("POST", {}), "/photos/review": ("POST", {"photo": 1}),
    "/checkout/order": ("POST", {"shopper": "measure"}), "/payment/charge": ("POST", {}),
    "/receipts/order": ("POST", {"lines": BASKET}), "/reports/sales": ("GET", {"quarter": 1}),
}
SLOW = {"/login", "/photo", "/report", "/accounts/login", "/photos/review", "/reports/sales"}
READ = "cat /sys/fs/cgroup/cpu.stat 2>/dev/null || cat /sys/fs/cgroup/cpuacct/cpuacct.usage"


def run(*args):
    return subprocess.run([*KUBECTL, "-n", NAMESPACE, *args], capture_output=True, text=True, check=True).stdout


def inside(service, command):
    return run("exec", f"deploy/{service}", "--", "sh", "-c", command)


def cpu_seconds(service):
    """Of all its pods together: `exec deploy/...` would read only one of them."""
    total = 0.0
    for pod in run("get", "pods", "-l", f"app={service}", "-o", "name").split():
        words = run("exec", pod, "--", "sh", "-c", READ).split()
        total += int(words[1]) / 1e6 if words[0] == "usage_usec" else int(words[0]) / 1e9
    return total


def memory_mb(service, field):
    """VmRSS is memory in use now; VmHWM is the highest since the last reset."""
    return int(inside(service, f"grep {field} /proc/1/status").split()[1]) / 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


def send(base, path, method, values, is_form, shopper="measure"):
    data = urllib.parse.urlencode(values)
    target = base + path + ("" if is_form or not data else "?" + data)
    request = urllib.request.Request(target, method=method, data=data.encode() if is_form else None,
                                     headers={"Cookie": f"shopper={shopper}; currency=EUR"})
    try:
        with OPENER.open(request, timeout=60) as reply:
            reply.read()
    except urllib.error.HTTPError as reply:
        if reply.code != 303:
            raise


def fill_cart(internal, shopper):
    send(internal, "/cart/empty", "POST", {"shopper": shopper}, False)
    for line in BASKET.split(","):
        code, quantity = line.split(":")
        send(internal, "/cart/add", "POST", {"shopper": shopper, "product": code, "quantity": quantity}, False)


def read_all(services):
    """CPU used so far by each service, with the time it was read."""
    with ThreadPoolExecutor(len(services)) as pool:
        return dict(zip(services, pool.map(lambda s: (cpu_seconds(s), time.monotonic()), services)))


def cost(base, internal, path, watched, idle, count):
    """CPU-seconds per request in each watched service, without what it uses when idle."""
    method, values = INPUTS.get(path, ("GET", {}))
    is_form = method == "POST" and base != internal
    # A checkout empties its cart, so each one gets a shopper whose cart was filled beforehand.
    shoppers = [f"measure{i}" for i in range(count)] if path in ("/checkout", "/checkout/order") else ["measure"] * count
    for shopper in sorted(set(shoppers)):
        fill_cart(internal, shopper)
    before = read_all(watched)
    for shopper in shoppers:
        send(base, path, method, {**values, "shopper": shopper} if path == "/checkout/order" else values, is_form, shopper)
    after = read_all(watched)
    return {s: max(0.0, after[s][0] - before[s][0] - idle[s] * (after[s][1] - before[s][1])) / count for s in watched}


def startup_seconds(service):
    pod = json.loads(run("get", "pods", "-l", f"app={service}", "-o", "json"))["items"][-1]
    ready = next(c["lastTransitionTime"] for c in pod["status"]["conditions"] if c["type"] == "Ready")
    return (datetime.fromisoformat(ready) - datetime.fromisoformat(pod["metadata"]["creationTimestamp"])).total_seconds()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--service", choices=SERVICES, help="measure this one only")
    parser.add_argument("--host", default="http://localhost")
    parser.add_argument("--count", type=int, default=200, help="requests per route; a tenth of it for the slowest ones")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    shoppers, internal = f"{args.host}:30080", f"{args.host}:30081"
    (args.out / "costs").mkdir(parents=True, exist_ok=True)

    # The storefront goes last, because its actions use memory in all the others.
    services = [args.service] if args.service else [*(s for s in SERVICES if s != "storefront"), "storefront"]
    # Pod start-up work and health checks also use CPU: let the first settle, then subtract the second.
    first = read_all(services)
    time.sleep(20)
    second = read_all(services)
    idle = {s: (second[s][0] - first[s][0]) / (second[s][1] - first[s][1]) for s in services}

    paths, memory = [], []
    for service in services:
        cpu, _, routes = SERVICES[service]
        costs = {}
        for path in routes:
            base = shoppers if service == "storefront" else internal
            if service != "storefront":  # memory first, because Python keeps some of what a request used
                inside(service, "echo 5 > /proc/1/clear_refs")  # restart the peak from what is in use now
                resting = memory_mb(service, "VmRSS")
                cost(base, internal, path, [service], idle, 1)
                memory.append({"route": path, "resting_mb": round(resting), "extra_mb": round(memory_mb(service, "VmHWM") - resting)})
            count = max(5, args.count // 10) if path in SLOW else args.count
            used = cost(base, internal, path, services if service == "storefront" else [service], idle, count)
            costs[backend(service, path)] = used[service]
            if service == "storefront":
                paths.append({"action": path, "total": round(1000 * sum(used.values()), 2),
                              **{s: round(1000 * u, 2) for s, u in used.items()}})
            print(f"{backend(service, path)}: {1000 * used[service]:.2f} ms", flush=True)
        (args.out / "costs" / f"{service}.json").write_text(json.dumps(
            {"cpu_seconds": costs, "pod_cores": cpu / 1000, "startup_seconds": startup_seconds(service)}, indent=1))
    for name, rows in (("paths", paths), ("memory", memory)):
        if rows:
            with (args.out / f"{name}{'-' + args.service if args.service else ''}.csv").open("w", newline="") as f:
                table = csv.DictWriter(f, rows[0])
                table.writeheader()
                table.writerows(rows)


if __name__ == "__main__":
    main()
