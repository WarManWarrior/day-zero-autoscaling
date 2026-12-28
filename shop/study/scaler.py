"""Run our autoscaler, or the Prophet one, on every service of the shop: one independent copy per service, in one container.

usage (inside the pilot-controllers image, started by shop_study.py): python scaler.py ours|reactive_costs|prophet --costs /out/costs.json
Both use the pilot's code from pilot/controllers. What differs from the pilot:
- ours: how often shoppers ask for each action at the front door, and what each action costs in this service. So a service behind a full
  storefront still sees its demand. It forecasts only from a rise too large to be chance (`chance`), because a few reports or photos in
  five seconds jump around. On the pilot's own logs this changes no decision. Everything else about how it decides is the pilot's.
- prophet: this service's CPU use, and its own CPU limit.
"""
import argparse
import functools
import json
import logging
import sys
import tempfile
import threading
import time
from pathlib import Path

from day_zero import DayZeroController, DayZeroPolicy, ReplicaLimits, RouteCosts, cores
from prophet_scaler import POD_CORES, ProphetPolicy

NAMESPACE, INTERVAL = "shop", 5.0
FRONT_DOOR = 'proxy="r_storefront_'
SETTINGS = {"ours": {"fill": 0.75, "forecast": True, "chance": 2.0}, "reactive_costs": {"fill": 0.65, "forecast": False}}      # the pilot's
HORIZON, TARGET = 15, 0.70


def log(service, event, **what):
    sys.stdout.write(json.dumps({"time": time.time(), "service": service, "event": event, **what}) + "\n")   # one write: threads share it
    sys.stdout.flush()


def front_door_only(page):
    return "\n".join(line for line in page.splitlines() if FRONT_DOOR in line) + "\n"


def cost_based(arm, service, costs, max_pods, metrics_url, core, apps):
    path = Path(tempfile.mkdtemp()) / "costs.json"
    path.write_text(json.dumps(costs))
    policy = DayZeroPolicy(RouteCosts.load(path), limits=ReplicaLimits(n_max=max_pods), **SETTINGS[arm])
    controller = DayZeroController(
        policy, costs_path=path, metrics_url=metrics_url, namespace=NAMESPACE, deployment=service, label_selector=f"app={service}",
        core_api=core, apps_api=apps, fetch=lambda url: front_door_only(DayZeroController._http_get(url)))
    controller.log = functools.partial(log, service)
    controller.run()


def prophet(service, costs, max_pods, apps, metrics):
    """The loop of prophet_scaler.py for one service."""
    policy = ProphetPolicy(HORIZON, limits=ReplicaLimits(n_max=max_pods), target=TARGET * costs["pod_cores"] / POD_CORES)
    start, seen = time.monotonic(), None
    due = start
    while True:
        try:
            items = metrics.list_namespaced_custom_object("metrics.k8s.io", "v1beta1", NAMESPACE, "pods", label_selector=f"app={service}")["items"]
            now = time.monotonic() - start
            newest = max((i["timestamp"] for i in items), default=None)
            if newest and newest != seen:
                seen = newest
                policy.add(now, sum(cores(c["usage"]["cpu"]) for i in items for c in i["containers"]))
            if policy.readings:
                current = apps.read_namespaced_deployment(service, NAMESPACE).spec.replicas
                pods = policy.decide(now, current)
                if pods != current:
                    apps.patch_namespaced_deployment_scale(service, NAMESPACE, {"spec": {"replicas": pods}})
                log(service, "decision", current=current, pods=pods)
        except Exception as e:  # keep scaling after one bad reading
            log(service, "tick_error", error=f"{type(e).__name__}: {e}")
        due = max(due + INTERVAL, time.monotonic())
        time.sleep(max(0, due - time.monotonic()))


def main():
    from kubernetes import client, config

    ap = argparse.ArgumentParser()
    ap.add_argument("arm", choices=[*SETTINGS, "prophet"])
    ap.add_argument("--costs", type=Path, required=True)
    ap.add_argument("--max-pods", type=int, required=True)
    ap.add_argument("--metrics-url", required=True)
    a = ap.parse_args()
    config.load_kube_config()
    logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
    threads = []
    for service, costs in json.loads(a.costs.read_text()).items():
        api = client.ApiClient()            # one connection pool each
        core, apps, metrics = client.CoreV1Api(api), client.AppsV1Api(api), client.CustomObjectsApi(api)
        what = (prophet, service, costs, a.max_pods, apps, metrics) if a.arm == "prophet" else (
            cost_based, a.arm, service, costs, a.max_pods, a.metrics_url, core, apps)
        threads.append(threading.Thread(target=what[0], args=what[1:], name=service))
    for t in threads:
        t.start()
        time.sleep(0.2)                     # spread the reads over the interval
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
