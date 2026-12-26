"""Day-zero autoscaler: scale on arriving requests and costs measured before release.

  python day_zero.py --costs costs.json --metrics-url http://.../metrics
      --namespace pilot --deployment app --selector app=app

It starts from CloudForge's idea of route costs, but shares no code with CloudForge's controller,
which behaves differently where a service has no history. This one:

- it reads requests as they arrive at HAProxy, so a full app cannot hide its own demand;
- it acts on the first reading that shows traffic;
- it keeps deciding while new pods start;
- it never asks the app to reject requests;
- it reloads route costs when the costs file changes, without mistaking that for growth.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

_SESSIONS = re.compile(r'^haproxy_backend_sessions_total\{proxy="([^"]+)"\} (\S+)$', re.MULTILINE)


def _ready_at(pod):
    for condition in pod.status.conditions or []:
        if condition.type == "Ready" and condition.status == "True":
            return condition.last_transition_time
    return None


def parse_arrivals(text: str, prefix: str = "r_") -> dict[str, float]:
    """Requests handed to each route's backend so far, including those still queued.

    ``haproxy_backend_http_requests_total`` looks similar but leaves out queued requests.
    """
    found = _SESSIONS.findall(text)
    return {name: float(value) for name, value in found if name.startswith(prefix)}


@dataclass
class ReplicaLimits:
    """Pod limits shared by every custom autoscaler, matching the HPAs they compete with."""

    n_min: int = 1
    n_max: int = 12
    tolerance: float = 0.10
    hold_seconds: float = 60.0
    _recent: list[tuple[float, int]] = field(default_factory=list)

    def settle(self, now: float, pods_needed: float, current: int) -> int:
        """Turn a fractional need into a pod count.

        As in the HPA: ignore needs within the tolerance of the current count, and only
        remove pods once nothing in the hold period has asked for them.
        """
        near = abs(pods_needed / max(current, 1) - 1.0) <= self.tolerance
        # The small allowance stops 3.0000000001 from becoming 4 pods.
        wanted = current if near else math.ceil(pods_needed - 1e-9)
        wanted = min(self.n_max, max(self.n_min, wanted))
        self._recent = [(t, n) for t, n in self._recent if now - t < self.hold_seconds]
        self._recent.append((now, wanted))
        if wanted < current:
            return min(current, max(n for _, n in self._recent))
        return wanted


@dataclass(frozen=True)
class RouteCosts:
    """What the sandbox measured for one version of the app."""

    cpu_seconds: dict[str, float]
    pod_cores: float
    startup_seconds: float

    @classmethod
    def load(cls, path: Path) -> RouteCosts:
        raw = json.loads(path.read_text(encoding="utf-8"))
        costs = cls(
            cpu_seconds={str(k): float(v) for k, v in raw["cpu_seconds"].items()},
            pod_cores=float(raw["pod_cores"]),
            startup_seconds=float(raw["startup_seconds"]),
        )
        if not costs.cpu_seconds or min(costs.cpu_seconds.values()) <= 0 or costs.pod_cores <= 0:
            raise ValueError(f"{path}: route costs and pod_cores must be positive")
        return costs

    def demand(self, rates: dict[str, float]) -> float:
        """CPU cores needed to serve these request rates."""
        missing = [r for r, rate in rates.items() if rate > 0 and r not in self.cpu_seconds]
        if missing:
            raise KeyError(f"no measured cost for {', '.join(sorted(missing))}")
        return sum(rate * self.cpu_seconds[r] for r, rate in rates.items() if rate > 0)


@dataclass
class DayZeroPolicy:
    """Decide how many pods are needed. Holds no Kubernetes or network code."""

    costs: RouteCosts
    fill: float = 0.75
    forecast: bool = True
    growth_threshold: float = 0.15
    interval_seconds: float = 5.0
    startup_gamma: float = 0.2
    limits: ReplicaLimits = field(default_factory=ReplicaLimits)
    startup_seconds: float = field(init=False)
    _last_rates: dict[str, float] | None = field(default=None, init=False)
    _last_time: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.startup_seconds = self.costs.startup_seconds

    def observe_startup(self, seconds: float) -> None:
        g = self.startup_gamma
        self.startup_seconds = (1 - g) * self.startup_seconds + g * seconds

    def decide(self, now: float, rates: dict[str, float], current: int) -> dict[str, float | int]:
        demand = self.costs.demand(rates)
        expected = demand
        if self.forecast and self._last_rates is not None and now > self._last_time:
            # Price the previous rates at today's costs, so a release is not read as growth.
            rise = demand - self.costs.demand(
                {r: v for r, v in self._last_rates.items() if r in self.costs.cpu_seconds}
            )
            if rise > self.growth_threshold * demand:
                # A pod asked for now serves after start-up, and the next chance to ask is
                # one interval away.
                ahead = self.startup_seconds + self.interval_seconds
                expected = demand + rise / (now - self._last_time) * ahead
        self._last_rates, self._last_time = dict(rates), now
        pods = self.limits.settle(now, expected / (self.costs.pod_cores * self.fill), current)
        return {"demand_cores": demand, "expected_cores": expected, "pods": pods}


class DayZeroController:
    """Connect the policy to HAProxy and one Kubernetes Deployment."""

    def __init__(
        self,
        policy: DayZeroPolicy,
        *,
        costs_path: Path,
        metrics_url: str,
        namespace: str,
        deployment: str,
        label_selector: str,
        core_api: object,
        apps_api: object,
        fetch: Callable[[str], str] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.policy = policy
        self.costs_path = costs_path
        self.metrics_url = metrics_url
        self.namespace = namespace
        self.deployment = deployment
        self.label_selector = label_selector
        self.core = core_api
        self.apps = apps_api
        self.fetch = fetch or self._http_get
        self.clock = clock
        self._costs_text = costs_path.read_text(encoding="utf-8")
        self._counts: dict[str, float] | None = None
        self._counted_at = 0.0
        self._timed_pods: set[str] | None = None

    @staticmethod
    def _http_get(url: str) -> str:
        with urllib.request.urlopen(url, timeout=2.0) as response:
            return response.read().decode("utf-8")

    @staticmethod
    def log(event: str, **details: object) -> None:
        print(json.dumps({"time": time.time(), "event": event, **details}), flush=True)

    def _reload_costs(self) -> None:
        text = self.costs_path.read_text(encoding="utf-8")
        if text != self._costs_text:
            self.policy.costs = RouteCosts.load(self.costs_path)
            self._costs_text = text
            self.log("costs_loaded", costs=self.policy.costs.cpu_seconds)

    def _time_new_pods(self) -> None:
        """Learn start-up time from pods as they become ready, without waiting for them."""
        pods = self.core.list_namespaced_pod(  # type: ignore[attr-defined]
            self.namespace, label_selector=self.label_selector
        ).items
        ready = {p.metadata.name: p for p in pods if _ready_at(p) is not None}
        if self._timed_pods is not None:
            for name in sorted(set(ready) - self._timed_pods):
                pod = ready[name]
                seconds = (_ready_at(pod) - pod.metadata.creation_timestamp).total_seconds()
                self.policy.observe_startup(max(0.0, seconds))
                self.log("pod_ready", pod=name, seconds=seconds,
                         startup_seconds=self.policy.startup_seconds)
        self._timed_pods = (self._timed_pods or set()) | set(ready)

    def tick(self) -> int | None:
        """Read, decide and scale once. Returns the new pod count if it changed."""
        self._reload_costs()
        counts, now = parse_arrivals(self.fetch(self.metrics_url)), self.clock()
        if not counts:
            raise RuntimeError("HAProxy returned no route counters")
        previous, elapsed = self._counts, now - self._counted_at
        self._counts, self._counted_at = counts, now
        if previous is None or elapsed <= 0:
            return None
        # After a proxy restart the counter starts again from zero.
        rates = {
            r: (n - previous[r] if n >= previous.get(r, 0.0) and r in previous else n) / elapsed
            for r, n in counts.items()
        }
        spec = self.apps.read_namespaced_deployment(  # type: ignore[attr-defined]
            self.deployment, self.namespace
        ).spec
        current = int(spec.replicas if spec.replicas is not None else 1)
        decision = self.policy.decide(now, rates, current)
        changed = decision["pods"] != current
        if changed:
            self.apps.patch_namespaced_deployment_scale(  # type: ignore[attr-defined]
                name=self.deployment,
                namespace=self.namespace,
                body={"spec": {"replicas": decision["pods"]}},
            )
        self.log("decision", rates=rates, current=current, **decision)
        # Learning start-up time comes last, so it never delays or blocks scaling.
        self._time_new_pods()
        return int(decision["pods"]) if changed else None

    def run(self) -> None:
        """Tick at fixed times, so a slow tick does not push later ones back."""
        due = self.clock()
        while True:
            try:
                self.tick()
            except Exception as exc:  # one bad reading must not stop scaling
                self.log("tick_error", error=f"{type(exc).__name__}: {exc}")
            due += self.policy.interval_seconds
            wait = due - self.clock()
            if wait > 0:
                time.sleep(wait)
            else:
                due = self.clock()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--costs", type=Path, required=True, help="JSON file; reloaded on change")
    parser.add_argument("--metrics-url", required=True, help="HAProxy's Prometheus page")
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--deployment", required=True)
    parser.add_argument("--selector", required=True)
    parser.add_argument("--fill", type=float, default=0.75, help="share of each pod to use")
    parser.add_argument("--max-pods", type=int, default=12)
    parser.add_argument("--no-forecast", action="store_true", help="react to current demand only")
    return parser


def main(argv: list[str] | None = None) -> int:
    from kubernetes import client, config

    args = build_parser().parse_args(argv)
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    policy = DayZeroPolicy(
        RouteCosts.load(args.costs),
        fill=args.fill,
        forecast=not args.no_forecast,
        limits=ReplicaLimits(n_max=args.max_pods),
    )
    DayZeroController(
        policy,
        costs_path=args.costs,
        metrics_url=args.metrics_url,
        namespace=args.namespace,
        deployment=args.deployment,
        label_selector=args.selector,
        core_api=client.CoreV1Api(),
        apps_api=client.AppsV1Api(),
    ).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
