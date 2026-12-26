"""Prophet-based autoscaler, recreated from the idea in Ahmad et al. (2025), doi 10.1016/j.jss.2025.112390.

This is not ProSmart HPA and shares no code with it. It forecasts the app's total CPU use and
asks for enough pods to serve the higher of the forecast and what the HPA CPU rule wants now.

  python prophet_scaler.py --horizon 25 [--history cpu.csv]     scale the app
  python prophet_scaler.py --record cpu.csv                     only log CPU, as training history
"""
import argparse
import csv
import json
import logging
import time
from datetime import datetime, timedelta

import pandas as pd
from day_zero import ReplicaLimits  # the same pod limits as our method

NAMESPACE, DEPLOYMENT, SELECTOR = "pilot", "app", "app=app"
POD_CORES, TARGET, INTERVAL, MIN_READINGS = 0.5, 0.70, 5.0, 4
UNITS = {"n": 1e-9, "u": 1e-6, "m": 1e-3}


def cores(quantity):
    """Kubernetes CPU quantity to cores: '250m', '1234567n' or '2'."""
    return float(quantity[:-1]) * UNITS[quantity[-1]] if quantity[-1] in UNITS else float(quantity)


def read_cpu(metrics_api):
    """(newest reading's time, total cores), or None if there are no readings."""
    items = metrics_api.list_namespaced_custom_object(
        "metrics.k8s.io", "v1beta1", NAMESPACE, "pods", label_selector=SELECTOR)["items"]
    if not items:
        return None
    total = sum(cores(c["usage"]["cpu"]) for i in items for c in i["containers"])
    return max(i["timestamp"] for i in items), total


def forecast(readings, ahead):
    """Highest total CPU Prophet expects between now and `ahead` seconds from now."""
    from prophet import Prophet

    epoch, last = datetime(2000, 1, 1), readings[-1][0]
    frame = pd.DataFrame({"ds": [epoch + timedelta(seconds=t) for t, _ in readings],
                          "y": [y for _, y in readings]})
    model = Prophet(growth="linear", yearly_seasonality=False, weekly_seasonality=False,
                    daily_seasonality=False, uncertainty_samples=0)
    model.fit(frame)
    steps = [epoch + timedelta(seconds=last + s) for s in (0, ahead / 2, ahead)]
    return max(0.0, float(model.predict(pd.DataFrame({"ds": steps}))["yhat"].max()))


class ProphetPolicy:
    def __init__(self, horizon, history=(), limits=None):
        self.horizon, self.limits = horizon, limits or ReplicaLimits()
        # History ends just before the first live reading.
        end = history[-1][0] + 15 if history else 0
        self.readings, self.expected = [(t - end, y) for t, y in history], None

    def add(self, now, total):
        self.readings.append((now, total))
        if len(self.readings) >= MIN_READINGS:
            self.expected = forecast(self.readings, self.horizon)

    def decide(self, now, current):
        # The HPA rule, measured pods x (average use / target), comes to total use / target.
        # Multiplying by the current count instead would grow it again on every stale reading.
        pods = self.readings[-1][1] / (POD_CORES * TARGET)
        if self.expected is not None:
            pods = max(pods, self.expected / (POD_CORES * TARGET))
        return self.limits.settle(now, pods, current)


def log(**what):
    print(json.dumps({"time": time.time(), **what}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horizon", type=float, default=25)
    ap.add_argument("--history")
    ap.add_argument("--record")
    a = ap.parse_args()
    from kubernetes import client, config
    config.load_kube_config()
    apps, metrics = client.AppsV1Api(), client.CustomObjectsApi()
    logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
    history = []
    if a.history:
        with open(a.history) as f:
            history = [(float(r["second"]), float(r["cores"])) for r in csv.DictReader(f)]
    out = open(a.record, "w", newline="") if a.record else None
    if out:
        csv.writer(out).writerow(["second", "cores"])
    policy, start, seen = ProphetPolicy(a.horizon, history), time.monotonic(), None
    due = start
    while True:
        try:
            now, got = time.monotonic() - start, read_cpu(metrics)
            if got and got[0] != seen:
                seen, total = got
                if out:
                    csv.writer(out).writerow([f"{now:.1f}", f"{total:.4f}"]); out.flush()
                else:
                    began = time.monotonic()
                    policy.add(now, total)
                    log(event="reading", cores=total, expected=policy.expected, fit_seconds=time.monotonic() - began)
            if not out and policy.readings and seen:
                current = apps.read_namespaced_deployment(DEPLOYMENT, NAMESPACE).spec.replicas
                pods = policy.decide(now, current)
                if pods != current:
                    apps.patch_namespaced_deployment_scale(DEPLOYMENT, NAMESPACE, {"spec": {"replicas": pods}})
                log(event="decision", current=current, pods=pods)
        except Exception as e:  # keep scaling after one bad reading
            log(event="tick_error", error=f"{type(e).__name__}: {e}")
        due = max(due + INTERVAL, time.monotonic())
        time.sleep(max(0, due - time.monotonic()))


if __name__ == "__main__":
    main()
