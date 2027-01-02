"""Run our autoscaler, or the Prophet one, on every service of an application: one independent copy per service, in one container.

usage (inside the pilot-controllers image, started by shop_study.py): python scaler.py ours|reactive_costs|prophet --costs /out/costs.json
Nothing here names the shop. For another application, give its costs file, --namespace and --front-door: how HAProxy's names for the actions
its users take begin. Deployments are named after their services and their pods carry the label app=<service>.
Both use the pilot's code from pilot/controllers. What differs from the pilot:
- ours: how often shoppers ask for each action at the front door, and what each action costs in this service. So a service behind a full
  storefront still sees its demand. It forecasts only from a rise too large to be chance (`chance`), because a few reports or photos in
  five seconds jump around. On the pilot's own logs this changes no decision. Everything else about how it decides is the pilot's.
- steady, steady_reactive: ours after the CPU fix (docs/CPU_FIX.md), learning costs from live CPU, with and without the forecast. Not yet run
  on a cluster. Their fill target still has to be tuned there.
- relief, relief_reactive: steady after its first trials (docs/TRIALS.md). One more pod whenever all pods are full, pods kept for 60 s like
  everybody else's, and learning may raise the measured costs but not lower them.
- planned: relief_reactive with a launch plan, frequency weights and a look-ahead on the whole crowd (docs/LAUNCH_PLAN.md). Needs --peak-rates: the requests per second to
  expect of each kind at the busiest moment. Not yet run on a cluster.
- elastic: planned, but running pods get more CPU during a rush, and more users than expected are no surprise (docs/METHOD_SEARCH.md). Needs --peak-rates
  too, and `top_up` in the costs file: how many times its usual CPU a pod can use. Not yet run on a cluster.
- seeded: one forecast, seeded before launch and corrected by live traffic, with elastic's top-up as a helper (docs/NOVELTY.md), one more pod when all pods are
  full, and costs that rise with the number of pods if the costs file has `cpu_factor` (docs/SLOWDOWN.md). Since 1 January 2027 waiting work
  gets CPU sooner and the forecast is a weighted average of simple guesses (docs/STRESS_AND_CLUMPS.md; these changes not yet run on a cluster). The newest method. Needs the same
  as elastic.
- seeded_alone: seeded without the borrowed top-up. Keeps more room instead (3.5 times its average miss, from simulation, never tuned on a cluster).
- on_time, on_time_blind, on_time_half, on_time_double: pods for how long requests would wait, without extra CPU for running pods (docs/NEW_IDEAS.md). `accept` in the costs
  file: seconds users accept to wait for each kind of request. Blind: nobody knows how many users to expect, so of --peak-rates only the shares count. Half and double: told
  half or twice the users in --peak-rates. Not yet run on a cluster.
- on_time_now: on_time without its forecast: pods for the crowd that is there now. Shows what the forecast is worth.
- top_up_only: gives running pods more CPU, by the same rule but without its forecast, and never changes their number. For an ordinary autoscaler beside it.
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

from day_zero import CostLearner, DayZeroController, DayZeroPolicy, FullPods, LaunchPlan, Misses, ReplicaLimits, RouteCosts, TopUp, Waits, cores
from prophet_scaler import POD_CORES, ProphetPolicy

INTERVAL = 5.0
SETTINGS = {"ours": {"fill": 0.75, "forecast": True, "chance": 2.0}, "reactive_costs": {"fill": 0.65, "forecast": False}}      # the pilot's
STEADY = {"steady": {}, "steady_reactive": {"forecast": False}, 
          "relief": {"hold_startups": 0.0}, "relief_reactive": {"forecast": False, "hold_startups": 0.0}}
ON_TIME = {"on_time": 1.0, "on_time_blind": None, "on_time_half": 0.5, "on_time_double": 2.0, "on_time_now": 1.0}       # users told / users in --peak-rates
NEEDS_PEAK = "planned", "elastic", "seeded", "seeded_alone", "top_up_only", *ON_TIME
HORIZON, TARGET = 15, 0.70


def log(service, event, **what):
    sys.stdout.write(json.dumps({"time": time.time(), "service": service, "event": event, **what}) + "\n")   # one write: threads share it
    sys.stdout.flush()


def front_door_only(page, prefix):
    return "\n".join(line for line in page.splitlines() if f'proxy="{prefix}' in line) + "\n"


def cost_based(arm, service, costs, a, core, apps, metrics):
    chosen = {"fill": a.target} if a.target else {}
    path = Path(tempfile.mkdtemp()) / "costs.json"
    path.write_text(json.dumps(costs))
    loaded, limits = RouteCosts.load(path), ReplicaLimits(n_max=a.max_pods)
    if arm == "planned":
        peak = json.loads(a.peak_rates.read_text())
        plan = LaunchPlan(peak, **({"share": a.target} if a.target else {}))
        policy = DayZeroPolicy.planned(loaded, peak, plan=plan, limits=limits, learner=CostLearner(low=1.0), relief=FullPods())
    elif arm in ("elastic", "top_up_only"):
        peak = json.loads(a.peak_rates.read_text())
        plan = {"plan": LaunchPlan({r: v * 0.8 for r, v in peak.items()}, share=a.target, rise=0.002)} if a.target and arm == "elastic" else {}
        policy = DayZeroPolicy.elastic(loaded, peak, limits=limits, learner=CostLearner(low=1.0) if arm == "elastic" else None,
                                       **plan, **({"top_up": TopUp(hurry=0.5)} if arm == "top_up_only" else {}))
    elif arm in ("seeded", "seeded_alone"):
        misses = {"misses": Misses(times=a.target)} if a.target else {}
        policy = DayZeroPolicy.seeded(loaded, json.loads(a.peak_rates.read_text()), top_up=arm == "seeded", limits=limits,
                                      learner=CostLearner(whole=True), relief=FullPods(), **misses)
    elif arm in ON_TIME:
        peak = {r: v * (ON_TIME[arm] or 1.0) for r, v in json.loads(a.peak_rates.read_text()).items()}
        now_only = {"room": 0.0, "spread": (0.0,), "busy_cost": 1.5} if arm == "on_time_now" else {}
        waits = Waits(accept=costs.get("accept", {}), **{**now_only, **({"busy_cost": a.target} if a.target else {})})
        policy = DayZeroPolicy.on_time(loaded, peak, users_known=ON_TIME[arm] is not None, waits=waits, limits=limits, learner=CostLearner(whole=True), relief=FullPods())
    elif arm in STEADY:
        relief = arm.startswith("relief")
        policy = DayZeroPolicy.steady(loaded, limits=limits, learner=CostLearner(low=1.0) if relief else CostLearner(),
                                      relief=FullPods() if relief else None, **{**STEADY[arm], **chosen})
    else:
        policy = DayZeroPolicy(loaded, limits=limits, **{**SETTINGS[arm], **chosen})
    controller = DayZeroController(
        policy, costs_path=path, metrics_url=a.metrics_url, namespace=a.namespace, deployment=service, label_selector=f"app={service}",
        core_api=core, apps_api=apps, metrics_api=metrics, fetch=lambda url: front_door_only(DayZeroController._http_get(url), a.front_door))
    controller.log = functools.partial(log, service)
    if arm == "top_up_only":
        controller.tick = controller.watch
    controller.run()


def prophet(service, costs, a, apps, metrics):
    """The loop of prophet_scaler.py for one service."""
    policy = ProphetPolicy(HORIZON, limits=ReplicaLimits(n_max=a.max_pods), target=(a.target or TARGET) * costs["pod_cores"] / POD_CORES)
    start, seen = time.monotonic(), None
    due = start
    while True:
        try:
            items = metrics.list_namespaced_custom_object("metrics.k8s.io", "v1beta1", a.namespace, "pods", label_selector=f"app={service}")["items"]
            now = time.monotonic() - start
            newest = max((i["timestamp"] for i in items), default=None)
            if newest and newest != seen:
                seen = newest
                policy.add(now, sum(cores(c["usage"]["cpu"]) for i in items for c in i["containers"]))
            if policy.readings:
                current = apps.read_namespaced_deployment(service, a.namespace).spec.replicas
                pods = policy.decide(now, current)
                if pods != current:
                    apps.patch_namespaced_deployment_scale(service, a.namespace, {"spec": {"replicas": pods}})
                log(service, "decision", current=current, pods=pods)
        except Exception as e:  # keep scaling after one bad reading
            log(service, "tick_error", error=f"{type(e).__name__}: {e}")
        due = max(due + INTERVAL, time.monotonic())
        time.sleep(max(0, due - time.monotonic()))


def main():
    from kubernetes import client, config

    ap = argparse.ArgumentParser()
    ap.add_argument("arm", choices=[*SETTINGS, *STEADY, *NEEDS_PEAK, "prophet"])
    ap.add_argument("--costs", type=Path, required=True)
    ap.add_argument("--max-pods", type=int, required=True)
    ap.add_argument("--metrics-url", required=True)
    ap.add_argument("--namespace", required=True)
    ap.add_argument("--front-door", required=True, help="for example r_storefront_")
    ap.add_argument("--target", type=float, help="share of a pod to fill, instead of the usual one (for tuning). For planned and elastic: the plan's share. For seeded: how many times its average miss the forecast keeps free. For on_time: how much more a request costs in a nearly full pod")
    ap.add_argument("--peak-rates", type=Path, help="{kind of request: how many per second to expect at the busiest moment}")
    a = ap.parse_args()
    if a.arm in NEEDS_PEAK and not a.peak_rates:
        ap.error(f"{a.arm} needs --peak-rates")
    config.load_kube_config()
    logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
    threads = []
    for service, costs in json.loads(a.costs.read_text()).items():
        api = client.ApiClient()            # one connection pool each
        core, apps, metrics = client.CoreV1Api(api), client.AppsV1Api(api), client.CustomObjectsApi(api)
        what = (prophet, service, costs, a, apps, metrics) if a.arm == "prophet" else (
            cost_based, a.arm, service, costs, a, core, apps, metrics)
        threads.append(threading.Thread(target=what[0], args=what[1:], name=service))
    for t in threads:
        t.start()
        time.sleep(0.2)                     # spread the reads over the interval
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
