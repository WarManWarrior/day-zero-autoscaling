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

Two parts were added for the second round (docs/SECOND_ROUND.md), and without them it decides as it did in the pilot:
costs that depend on the number of pods (``cpu_factor`` in the costs file) and ``--live-check``.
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
_ANSWERED = re.compile(
    r'^haproxy_backend_http_responses_total\{proxy="([^"]+)",code="2xx"\} (\S+)$', re.MULTILINE
)
_UNITS = {"n": 1e-9, "u": 1e-6, "m": 1e-3}


def cores(quantity: str) -> float:
    """Kubernetes CPU quantity to cores: '250m', '1234567n' or '2'."""
    if quantity[-1] in _UNITS:
        return float(quantity[:-1]) * _UNITS[quantity[-1]]
    return float(quantity)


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


def parse_answered(text: str, prefix: str = "r_") -> dict[str, float]:
    """Requests each route has answered successfully so far."""
    return {n: float(v) for n, v in _ANSWERED.findall(text) if n.startswith(prefix)}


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
    # (pods, how many times the measured cost a request takes with that many pods running)
    cpu_factor: tuple[tuple[int, float], ...] = ((1, 1.0),)

    @classmethod
    def load(cls, path: Path) -> RouteCosts:
        raw = json.loads(path.read_text(encoding="utf-8"))
        costs = cls(
            cpu_seconds={str(k): float(v) for k, v in raw["cpu_seconds"].items()},
            pod_cores=float(raw["pod_cores"]),
            startup_seconds=float(raw["startup_seconds"]),
            cpu_factor=tuple(sorted((int(n), float(f)) for n, f in raw.get("cpu_factor", [[1, 1.0]]))),
        )
        if not costs.cpu_seconds or min(costs.cpu_seconds.values()) <= 0 or costs.pod_cores <= 0:
            raise ValueError(f"{path}: route costs and pod_cores must be positive")
        if not costs.cpu_factor or min(f for _, f in costs.cpu_factor) <= 0:
            raise ValueError(f"{path}: cpu_factor must be positive")
        return costs

    def factor(self, pods: float) -> float:
        """Straight lines between the measured pod counts, flat beyond them."""
        points = self.cpu_factor
        if pods <= points[0][0]:
            return points[0][1]
        for (n0, f0), (n1, f1) in zip(points, points[1:]):
            if pods <= n1:
                return f0 + (f1 - f0) * (pods - n0) / (n1 - n0)
        return points[-1][1]

    def pods_for(self, demand: float, fill: float, n_max: int) -> float:
        """Smallest number of pods, as a fraction, that covers this demand when priced at that number."""
        def need(n: int) -> float:
            return demand * self.factor(n) / (self.pod_cores * fill)

        if need(1) <= 1:
            return need(1)
        for n in range(2, n_max + 1):
            short, spare = need(n - 1) - (n - 1), n - need(n)
            if spare >= 0:
                return n - 1 + short / (short + spare)
        return max(float(n_max), need(n_max))

    def demand(self, rates: dict[str, float]) -> float:
        """CPU cores needed to serve these request rates."""
        missing = [r for r, rate in rates.items() if rate > 0 and r not in self.cpu_seconds]
        if missing:
            raise KeyError(f"no measured cost for {', '.join(sorted(missing))}")
        return sum(rate * self.cpu_seconds[r] for r, rate in rates.items() if rate > 0)


@dataclass
class LiveCheck:
    """Raise the measured costs when live CPU shows they are too low. Never lowers them.

    With room to spare, CPU per answered request is compared with the prediction. Full pods can't use more CPU, so that
    comparison would hide a shortage: pods that stay full are taken as a sign that one more is needed.
    """

    pod_limit: float = 0.5
    full: float = 0.95
    full_seconds: float = 30.0
    window_seconds: float = 60.0
    settle_seconds: float = 30.0
    margin: float = 0.15
    most: float = 2.0
    correction: float = field(default=1.0, init=False)
    _since: float = field(default=0.0, init=False)
    _pods: frozenset[str] | None = field(default=None, init=False)
    _cpu: list[tuple[float, float, float]] = field(default_factory=list, init=False)
    _answered: list[tuple[float, dict[str, float]]] = field(default_factory=list, init=False)
    _seen: str = field(default="", init=False)

    def forget(self) -> None:
        """A release: earlier readings and corrections say nothing about the new version."""
        self.correction, self._pods = 1.0, None

    def observe(
        self, now: float, ready: frozenset[str], wanted: int, reading: tuple[str, dict[str, float]],
        answered: dict[str, float], costs: RouteCosts,
    ) -> bool:
        """Take one reading of CPU per pod. Returns True if the pods have been full for long enough to need another."""
        if ready != self._pods or len(ready) != wanted:
            self._pods, self._since = (ready if len(ready) == wanted else None), now
            self._cpu, self._answered = [], []
            return False
        if now - self._since < self.settle_seconds:
            return False
        self._answered = [x for x in self._answered if now - x[0] <= self.window_seconds] + [(now, answered)]
        taken, use = reading
        if taken == self._seen or not ready <= set(use):
            return False
        self._seen = taken
        total = sum(use[p] for p in ready)
        self._cpu = [x for x in self._cpu if now - x[0] <= self.window_seconds]
        self._cpu.append((now, total, total / (len(ready) * self.pod_limit)))
        recent = [share for t, _, share in self._cpu if now - t <= self.full_seconds]
        if now - self._cpu[0][0] >= self.full_seconds and sum(recent) / len(recent) > self.full:
            return self.correction < self.most
        (t0, first), (t1, last) = self._answered[0], self._answered[-1]
        if t1 - t0 >= self.window_seconds - 10 and all(last[r] >= first.get(r, 0.0) for r in last):
            rates = {r: (n - first.get(r, 0.0)) / (t1 - t0) for r, n in last.items()}
            expected = costs.demand(rates) * costs.factor(len(ready))
            used = sum(x[1] for x in self._cpu) / len(self._cpu)
            if expected > 0 and used / expected > self.correction * (1 + self.margin):
                self.correction = min(self.most, used / expected)
        return False


@dataclass
class DayZeroPolicy:
    """Decide how many pods are needed. Holds no Kubernetes or network code."""

    costs: RouteCosts
    fill: float = 0.75
    forecast: bool = True
    growth_threshold: float = 0.15
    chance: float = 0.0     # also ignore a rise below this many standard deviations of random arrivals (0: the pilot)
    interval_seconds: float = 5.0
    startup_gamma: float = 0.2
    limits: ReplicaLimits = field(default_factory=ReplicaLimits)
    check: LiveCheck | None = None
    startup_seconds: float = field(init=False)
    _last_rates: dict[str, float] | None = field(default=None, init=False)
    _last_time: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.startup_seconds = self.costs.startup_seconds

    def observe_startup(self, seconds: float) -> None:
        g = self.startup_gamma
        self.startup_seconds = (1 - g) * self.startup_seconds + g * seconds

    def _spread(self, rates: dict[str, float], seconds: float) -> float:
        """How far apart two readings of the same steady traffic usually are, in cores. A count of n random
        arrivals varies by about sqrt(n), so a few heavy requests jump around and thousands of light ones don't."""
        cost, last = self.costs.cpu_seconds, self._last_rates or {}
        return math.sqrt(sum((v + last.get(r, 0.0)) * cost.get(r, 0.0) ** 2 for r, v in rates.items()) / seconds)

    def _need(self, demand: float) -> float:
        correction = self.check.correction if self.check else 1.0
        return self.costs.pods_for(demand * correction, self.fill, self.limits.n_max)

    def decide(
        self, now: float, rates: dict[str, float], current: int, full: bool = False
    ) -> dict[str, float | int]:
        demand = self.costs.demand(rates)
        expected = demand
        if self.forecast and self._last_rates is not None and now > self._last_time:
            # Price the previous rates at today's costs, so a release is not read as growth.
            rise = demand - self.costs.demand(
                {r: v for r, v in self._last_rates.items() if r in self.costs.cpu_seconds}
            )
            if rise > max(self.growth_threshold * demand, self.chance * self._spread(rates, now - self._last_time)):
                # A pod asked for now serves after start-up, and the next chance to ask is
                # one interval away.
                ahead = self.startup_seconds + self.interval_seconds
                expected = demand + rise / (now - self._last_time) * ahead
        self._last_rates, self._last_time = dict(rates), now
        if full and self.check and demand > 0:
            # Raise the costs until this demand asks for one more pod, so that it also stays.
            top = min(current + 1, self.limits.n_max)
            covered = top * self.costs.pod_cores * self.fill / self.costs.factor(top)
            self.check.correction = min(self.check.most, max(self.check.correction, covered / demand))
        pods = self.limits.settle(now, self._need(expected), current)
        if full and self._need(demand) > current:
            pods = max(pods, min(current + 1, self.limits.n_max))      # the 10% tolerance must not hide it
        decision: dict[str, float | int] = {"demand_cores": demand, "expected_cores": expected, "pods": pods}
        if self.check:
            decision.update(correction=self.check.correction, full=int(full))
        return decision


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
        metrics_api: object = None,
    ) -> None:
        self.policy = policy
        self.costs_path = costs_path
        self.metrics_url = metrics_url
        self.namespace = namespace
        self.deployment = deployment
        self.label_selector = label_selector
        self.core = core_api
        self.apps = apps_api
        self.metrics = metrics_api
        self.fetch = fetch or self._http_get
        self.clock = clock
        self._costs_text = costs_path.read_text(encoding="utf-8")
        self._counts: dict[str, float] | None = None
        self._counted_at = 0.0
        self._timed_pods: set[str] | None = None
        self._ready: frozenset[str] = frozenset()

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
            if self.policy.check:
                self.policy.check.forget()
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
        self._ready = frozenset(
            n for n, p in ready.items() if getattr(p.metadata, "deletion_timestamp", None) is None
        )

    def _pods_full(self, now: float, page: str, current: int) -> bool:
        """The live check. If CPU can't be read, scaling goes on without it."""
        if self.policy.check is None:
            return False
        try:
            items = self.metrics.list_namespaced_custom_object(  # type: ignore[attr-defined]
                "metrics.k8s.io", "v1beta1", self.namespace, "pods", label_selector=self.label_selector
            )["items"]
            if not items:
                return False
            use = {i["metadata"]["name"]: sum(cores(c["usage"]["cpu"]) for c in i["containers"]) for i in items}
            reading = (max(i["timestamp"] for i in items), use)
            return self.policy.check.observe(
                now, self._ready, current, reading, parse_answered(page), self.policy.costs
            )
        except Exception as exc:
            self.log("check_error", error=f"{type(exc).__name__}: {exc}")
            return False

    def tick(self) -> int | None:
        """Read, decide and scale once. Returns the new pod count if it changed."""
        self._reload_costs()
        page, now = self.fetch(self.metrics_url), self.clock()
        counts = parse_arrivals(page)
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
        decision = self.policy.decide(now, rates, current, self._pods_full(now, page, current))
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
    parser.add_argument("--live-check", action="store_true", help="raise the costs when live CPU shows they are too low")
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
        check=LiveCheck() if args.live_check else None,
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
        metrics_api=client.CustomObjectsApi(),
    ).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
