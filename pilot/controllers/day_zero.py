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

Three more were added after the first launch with real traffic (docs/CPU_FIX.md), off unless asked for: ``--steady``, ``--learn-costs`` and memory
(``memory`` in the costs file). Nothing here knows any application: what differs between them is in the costs file.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import NormalDist

_SESSIONS = re.compile(r'^haproxy_backend_sessions_total\{proxy="([^"]+)"\} (\S+)$', re.MULTILINE)
_ANSWERED = re.compile(
    r'^haproxy_backend_http_responses_total\{proxy="([^"]+)",code="[23]xx"\} (\S+)$', re.MULTILINE
)
_OPEN = re.compile(r'^haproxy_backend_current_sessions\{proxy="([^"]+)"\} (\S+)$', re.MULTILINE)
_UNITS = {"n": 1e-9, "u": 1e-6, "m": 1e-3}


def cores(quantity: str) -> float:
    """Kubernetes CPU quantity to cores: '250m', '1234567n' or '2'."""
    if quantity[-1] in _UNITS:
        return float(quantity[:-1]) * _UNITS[quantity[-1]]
    return float(quantity)


def megabytes(quantity: str) -> float:
    """Kubernetes memory quantity to MB of 1024 x 1024 bytes: '51200Ki', '64Mi' or '1000000'."""
    unit = {"Ki": 1 / 1024, "Mi": 1.0, "Gi": 1024.0}.get(quantity[-2:])
    return float(quantity[:-2]) * unit if unit else float(quantity) / 2**20


def _ready_at(pod):
    return next((c.last_transition_time for c in pod.status.conditions or [] if c.type == "Ready" and c.status == "True"), None)


def parse_arrivals(text: str, prefix: str = "r_") -> dict[str, float]:
    """Requests handed to each route's backend so far, including those still queued.

    ``haproxy_backend_http_requests_total`` looks similar but leaves out queued requests.
    """
    return {n: float(v) for n, v in _SESSIONS.findall(text) if n.startswith(prefix)}


def parse_answered(text: str, prefix: str = "r_") -> dict[str, float]:
    """Requests each route has answered successfully so far. A redirect is an answer too: many forms end with one."""
    out: dict[str, float] = {}
    for n, v in _ANSWERED.findall(text):
        if n.startswith(prefix):
            out[n] = out.get(n, 0.0) + float(v)
    return out


def parse_open(text: str, prefix: str = "r_") -> dict[str, float]:
    """Requests of each route that are waiting or being worked on at this moment."""
    return {n: float(v) for n, v in _OPEN.findall(text) if n.startswith(prefix)}


@dataclass
class ReplicaLimits:
    """Pod limits shared by every custom autoscaler, matching the HPAs they compete with."""

    n_min: int = 1
    n_max: int = 12
    tolerance: float = 0.10
    hold_seconds: float = 60.0
    _recent: list[tuple[float, int]] = field(default_factory=list)

    def settle(self, now: float, pods_needed: float, current: int, at_least: int = 0) -> int:
        """Turn a fractional need into a pod count.

        As in the HPA: ignore needs within the tolerance of the current count, and only
        remove pods once nothing in the hold period has asked for them.
        """
        wanted = min(self.n_max, max(self.whole(pods_needed, current), at_least))
        self._recent = [(t, n) for t, n in self._recent if now - t < self.hold_seconds]
        self._recent.append((now, wanted))
        if wanted < current:
            return min(current, max(n for _, n in self._recent))
        return wanted

    def whole(self, pods_needed: float, current: int) -> int:
        near = abs(pods_needed / max(current, 1) - 1.0) <= self.tolerance
        # The small allowance stops 3.0000000001 from becoming 4 pods.
        wanted = current if near else math.ceil(pods_needed - 1e-9)
        return min(self.n_max, max(self.n_min, wanted))


@dataclass(frozen=True)
class RouteCosts:
    """What the sandbox measured for one version of the app."""

    cpu_seconds: dict[str, float]
    pod_cores: float
    startup_seconds: float
    # (pods, how many times the measured cost a request takes with that many pods running)
    cpu_factor: tuple[tuple[float, float], ...] = ((1, 1.0),)
    # Extra memory a request holds x how long it holds it, and the memory one pod has for that. None: scale on CPU only.
    memory_mb_seconds: dict[str, float] = field(default_factory=dict)
    pod_memory_mb: float | None = None
    # How many times its usual CPU a pod can put to use, measured before release. 1: a pod can't use more, so it never gets more.
    top_up: float = 1.0

    @classmethod
    def load(cls, path: Path) -> RouteCosts:
        raw = json.loads(path.read_text(encoding="utf-8"))
        memory = raw.get("memory")
        costs = cls(
            cpu_seconds={str(k): float(v) for k, v in raw["cpu_seconds"].items()},
            pod_cores=float(raw["pod_cores"]),
            startup_seconds=float(raw["startup_seconds"]),
            cpu_factor=tuple(sorted((int(n), float(f)) for n, f in raw.get("cpu_factor", [[1, 1.0]]))),
            memory_mb_seconds={str(k): float(v) for k, v in memory["mb_seconds"].items()} if memory else {},
            pod_memory_mb=float(memory["limit_mb"]) - float(memory["idle_mb"]) if memory else None,
            top_up=float(raw.get("top_up", 1.0)),
        )
        if not costs.cpu_seconds or min(costs.cpu_seconds.values()) <= 0 or costs.pod_cores <= 0:
            raise ValueError(f"{path}: route costs and pod_cores must be positive")
        if not costs.cpu_factor or min(f for _, f in costs.cpu_factor) <= 0:
            raise ValueError(f"{path}: cpu_factor must be positive")
        if costs.top_up < 1:
            raise ValueError(f"{path}: top_up is how many times its usual CPU a pod can use, so 1 or more")
        if memory and (costs.pod_memory_mb <= 0 or min(costs.memory_mb_seconds.values(), default=0) < 0):
            raise ValueError(f"{path}: a pod needs more memory than it uses when idle, and memory costs can't be negative")
        return costs

    @property
    def patience(self) -> float:
        """Seconds users accept to wait: 1, or 2.5 times what the heaviest request takes on a pod of its own."""
        return max(1.0, 2.5 * max(self.cpu_seconds.values()) / self.pod_cores)

    def factor(self, pods: float) -> float:
        """Straight lines between the measured pod counts, flat beyond them."""
        points = self.cpu_factor
        if pods <= points[0][0]:
            return points[0][1]
        for (n0, f0), (n1, f1) in zip(points, points[1:]):
            if pods <= n1:
                return f0 + (f1 - f0) * (pods - n0) / (n1 - n0)
        return points[-1][1]

    def at_busiest(self, peak_rates: dict[str, float], n_max: int) -> RouteCosts:
        """The same costs, but never counting on more work per pod than at the busiest moment expected, however few pods run now.
        With still more pods than that, each is counted on for even less (docs/SLOWDOWN.md)."""
        most = self.pods_for(self.demand({r: v for r, v in peak_rates.items() if r in self.cpu_seconds}), 1.0, n_max)
        at_most = self.factor(most)
        return replace(self, cpu_factor=((most, at_most), *((n, max(f, at_most)) for n, f in self.cpu_factor if n > most)))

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

    def pods_for_memory(self, rates: dict[str, float], fill: float) -> float:
        """Pods needed to hold the requests in progress: on average, rate x how long each one stays."""
        if self.pod_memory_mb is None:
            return 0.0
        return sum(v * self.memory_mb_seconds.get(r, 0.0) for r, v in rates.items() if v > 0) / (self.pod_memory_mb * fill)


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
class FullPods:
    """Notice that every pod is working flat out, on average, over one reading of live CPU.

    Demand counted at the front door misses this. Users who wait for a slow page ask for less, so while the pods are drowning the
    count falls and pods would even be removed (seen in the trial runs, docs/TRIALS.md).
    """

    full: float = 0.95
    settle_seconds: float = 15.0    # a reading covers about 15 s, so it must begin after the pods became ready
    _pods: frozenset[str] | None = field(default=None, init=False)
    _since: float = field(default=0.0, init=False)
    _seen: str = field(default="", init=False)

    def observe(self, now: float, ready: frozenset[str], wanted: int, reading: tuple[str, dict[str, float]], pod_cores: float) -> bool:
        """True once for each new reading with full pods. Never while pods are still starting or stopping."""
        taken, use = reading
        if not ready or len(ready) != wanted or ready != self._pods:
            self._pods, self._since, self._seen = ready, now, taken
            return False
        if taken == self._seen or now - self._since < self.settle_seconds or not ready <= set(use):
            return False
        self._seen = taken
        return sum(use[p] for p in ready) > self.full * len(ready) * pod_cores


@dataclass
class CostLearner:
    """Learn from live CPU what each route really costs, starting from the measured costs. Raises and lowers them.

    Each reading says only what all routes used together. A Kalman filter shares the difference out: most of it goes to the routes
    that explain most of the CPU. Readings count only while the same pods are ready, so that starting pods don't blur them.
    """

    prior: float = 0.3          # how far off a measured cost may be (standard deviation, as a share)
    noise: float = 0.1          # the same for one live reading
    drift: float = 0.02         # how much a cost may change between two readings
    low: float = 0.5
    high: float = 2.0
    whole: bool = False         # one kind may turn out cheaper, but in the recent mix all together never count for less than measured (instead of low=1, which adds up noise)
    settle_seconds: float = 20.0
    window_seconds: float = 30.0
    full: float = 0.95
    times: dict[str, float] = field(default_factory=dict, init=False)       # route: live cost / measured cost
    _mix: dict[str, float] = field(default_factory=dict, init=False)        # route: cores it took lately, as measured
    _spread: dict[str, dict[str, float]] = field(default_factory=dict, init=False)
    _pods: frozenset[str] = field(default=frozenset(), init=False)
    _since: float = field(default=0.0, init=False)
    _first: tuple[float, dict[str, float]] | None = field(default=None, init=False)
    _use: list[float] = field(default_factory=list, init=False)
    _seen: str = field(default="", init=False)

    def forget(self) -> None:
        self.times, self._spread, self._mix, self._pods = {}, {}, {}, frozenset()

    def apply(self, costs: RouteCosts) -> RouteCosts:
        times = self.times
        if self.whole and self._mix:
            together = sum(x * times.get(r, 1.0) for r, x in self._mix.items()) / sum(self._mix.values())
            times = {r: x / min(1.0, together) for r, x in times.items()}
        return replace(costs, cpu_seconds={r: c * times.get(r, 1.0) for r, c in costs.cpu_seconds.items()})

    def observe(self, now: float, ready: frozenset[str], reading: tuple[str, dict[str, float]], answered: dict[str, float],
                costs: RouteCosts) -> None:
        if not ready or ready != self._pods:
            self._pods, self._since, self._first = ready, now, None
            return
        if now - self._since < self.settle_seconds:
            return
        taken, use = reading
        if self._first is None:
            self._first, self._use, self._seen = (now, dict(answered)), [], taken
            return
        if taken != self._seen and ready <= set(use):
            self._seen = taken
            self._use.append(sum(use[p] for p in ready))
        start, before = self._first
        if now - start < self.window_seconds or not self._use:
            return
        self._first = None
        if any(n < before.get(r, 0.0) for r, n in answered.items()):
            return              # the proxy restarted
        rates = {r: (n - before.get(r, 0.0)) / (now - start) for r, n in answered.items() if r in costs.cpu_seconds}
        self.learn(rates, sum(self._use) / len(self._use), len(ready), costs)

    def learn(self, rates: dict[str, float], used: float, pods: int, costs: RouteCosts) -> None:
        part = {r: v * costs.cpu_seconds[r] * costs.factor(pods) for r, v in rates.items() if v > 0}
        expected = sum(x * self.times.get(r, 1.0) for r, x in part.items())
        if expected < 0.05 * costs.pod_cores:
            return              # mostly what an idle pod uses
        self._mix = {r: 0.8 * self._mix.get(r, 0.0) + 0.2 * part.get(r, 0.0) for r in {*self._mix, *part}}
        if used < expected and used > self.full * pods * costs.pod_cores:
            return              # full pods can't show a higher cost, and this isn't a sign of a lower one
        for r in part:
            self.times.setdefault(r, 1.0)
            self._spread.setdefault(r, {})[r] = self._spread.get(r, {}).get(r, self.prior**2) + self.drift**2
        cov = {r: sum(self._spread[r].get(q, 0.0) * x for q, x in part.items()) for r in self.times}
        gain = {r: c / (sum(cov[q] * x for q, x in part.items()) + (self.noise * expected) ** 2) for r, c in cov.items()}
        for r in self.times:
            self.times[r] = min(self.high, max(self.low, self.times[r] + gain[r] * (used - expected)))
            for q in self.times:
                self._spread[r][q] = self._spread[r].get(q, 0.0) - gain[r] * cov[q]


@dataclass(frozen=True)
class LaunchPlan:
    """Pods to keep ready, worked out before anyone has used the application. Nothing here belongs to one application.

    What it needs is known on day zero: how many requests of each kind to expect at the busiest moment, what each costs, and how long a pod
    takes to start. From those:
    - always enough for `share` of the busiest moment. A service that one pod can carry then keeps one pod;
    - on top of what is needed now, enough for the users who can arrive while a pod starts, if load rises by `rise` of the busiest moment
      each second. So a service that starts slowly keeps more to spare than one that starts at once.
    Both count completely full pods, because they are for the seconds until new pods are ready.
    """

    peak_rates: dict[str, float]
    share: float = 0.3
    rise: float = 0.005

    def pods(self, now: dict[str, float], lead: float, costs: RouteCosts, n_max: int) -> float:
        def need(rates: dict[str, float]) -> float:
            return max(costs.pods_for(costs.demand(rates), 1.0, n_max), costs.pods_for_memory(rates, 1.0))

        peak, current = need(self.peak_rates), need(now)
        return max(self.share * peak, min(max(peak, current), current + self.rise * lead * peak))


@dataclass
class Guesses:
    """Where the crowd will be when a new pod is ready: a weighted average of a few simple guesses, none of which needs history.

    It stays as it is; it goes on rising or falling for a little (4 s) or longer (10 s); it goes back to the average of the last minute; or half way
    back. All start equal. Each guess is checked once its time has come, and loses weight for what it missed over the last two minutes
    (the exponentially weighted average of experts, a standard method).
    """

    average_seconds: float = 60.0
    memory_seconds: float = 120.0
    strict: float = 20.0            # how quickly a guess that misses loses its weight
    _past: list[tuple[float, float, float]] = field(default_factory=list, init=False)   # (when, crowd, for how many seconds)
    _missed: list[float] = field(default_factory=lambda: [0.0] * 5, init=False)
    _waiting: list[tuple[float, list[float]]] = field(default_factory=list, init=False)
    _clock: float = field(default=0.0, init=False)

    def soon(self, seconds: float, crowd: float, slope: float, lead: float, most: float) -> float:
        self._clock += seconds
        while self._waiting and self._waiting[0][0] <= self._clock + 1e-6:
            _, said = self._waiting.pop(0)
            keep = math.exp(-seconds / self.memory_seconds)
            self._missed = [m * keep + abs(g - crowd) / max(most, 1e-9) for m, g in zip(self._missed, said)]
        self._past.append((self._clock, crowd, seconds))
        self._past = [x for x in self._past if x[0] > self._clock - self.average_seconds + 1e-6]
        # Seconds before the first reading count as empty, as they were.
        average = sum(v * s for _, v, s in self._past) / self.average_seconds
        said = [crowd, *(max(0.0, crowd + slope * d * (1 - math.exp(-lead / d))) for d in (4.0, 10.0)), average, (crowd + average) / 2]
        self._waiting.append((self._clock + lead, said))
        least = min(self._missed)
        weight = [math.exp(-self.strict * (m - least)) for m in self._missed]
        return sum(w * g for w, g in zip(weight, said)) / sum(weight)


@dataclass
class Crowd:
    """Read demand and its trend from everything users ask for, not from each kind of request alone.

    A few heavy requests in five seconds say little: two more may be chance. Hundreds of requests of all kinds say a lot. So each kind's rate is a
    mix of its own latest count and its usual share of the crowd. A kind that comes often is believed at once, a rare one hardly:
    the weight of its own count is n / (n + usual), where n is how many are expected in one reading. The usual shares start from
    what was expected before launch and follow what users really do. The trend comes from the crowd too, and is expected to fade.
    """

    peak_rates: dict[str, float]
    usual: float = 20.0
    memory_seconds: float = 60.0
    prior_seconds: float = 30.0     # what was expected before launch counts as much as this long at the busiest moment
    damping_seconds: float = 10.0
    _seen: dict[str, float] = field(default_factory=dict, init=False)
    _last: float | None = field(default=None, init=False)
    weigh: bool = False             # instead of one trend: several simple guesses, each trusted by how little it missed so far (Guesses)
    guesses: Guesses | None = field(default=None, init=False)
    soon: float = field(default=0.0, init=False)        # the forecast before it is limited to the busiest moment expected

    def read(self, seconds: float, rates: dict[str, float], lead: float) -> tuple[dict[str, float], float]:
        """(rates now, how many times larger the crowd is expected to be `lead` seconds from now: 1 or more)"""
        crowd, most = sum(rates.values()), sum(self.peak_rates.values())
        keep, prior = math.exp(-seconds / self.memory_seconds), self.prior_seconds
        self._seen = {r: self._seen.get(r, 0.0) * keep + v * seconds for r, v in rates.items()}
        total = prior * most + sum(self._seen.values())
        out = {}
        for r, v in rates.items():
            usual = crowd * (prior * self.peak_rates.get(r, 0.0) + self._seen[r]) / total
            weight = usual * seconds / max(usual * seconds + self.usual, 1e-9)
            out[r] = weight * v + (1 - weight) * usual
        slope = (crowd - self._last) / seconds if self._last is not None else 0.0
        self._last = crowd
        soon = max(0.0, crowd + slope * self.damping_seconds * (1 - math.exp(-lead / self.damping_seconds)))
        if self.weigh:
            self.guesses = self.guesses or Guesses()
            soon = self.guesses.soon(seconds, crowd, slope, lead, most)
        self.soon = soon
        return out, max(0.0 if self.weigh else 1.0, min(soon, max(crowd, most)) / crowd) if crowd > 0 else 1.0


@dataclass
class Misses:
    """How far above the forecast the crowd usually ends up by the time a new pod is ready, as a share of the busiest moment expected.

    Most rushes give no warning, so the forecast needs room for what it misses. How much room is learned from its own misses while the service
    runs. Before launch there are none, so the first value is worked out from the start-up time: a crowd that moves at random strays with the
    square root of the time. With misses that fall off exponentially, 3.5 times the average miss is exceeded about three times in a hundred.
    """

    first: float = 0.08     # the average miss assumed before launch, for a pod that is ready 20 s after it was asked for
    times: float = 3.5
    memory_seconds: float = 120.0
    average: float | None = field(default=None, init=False)
    _waiting: list[tuple[float, float]] = field(default_factory=list, init=False)

    def room(self, now: float, seconds: float, crowd: float, soon: float, most: float, lead: float) -> float:
        """Share of the busiest moment to keep free on top of the forecast. An idle service teaches nothing, so it keeps the first value."""
        if self.average is None:
            self.average = self.first * math.sqrt(lead / 20.0)
        while self._waiting and self._waiting[0][0] <= now:
            _, forecast = self._waiting.pop(0)
            if forecast > 0.02 * most:
                self.average += (1 - math.exp(-seconds / self.memory_seconds)) * (max(0.0, crowd - forecast) / most - self.average)
        self._waiting.append((now + lead, soon))
        return self.times * self.average


@dataclass
class TopUp:
    """How much CPU each running pod gets now, as a multiple of its usual amount. Changing it takes about a second, a new pod its whole start-up.

    The number of pods follows the weighted counts and the look-ahead, because a pod is slow to come and is kept for a while. This follows what
    users really asked for in the last reading, what is still unanswered, and the same look-ahead, because it can be given back at once.
    So a clump of rare heavy requests, or a rush while pods start, is served without one more pod.
    """

    most: float = 2.0       # a pod never gets more than this, even if it could use it (RouteCosts.top_up)
    step: float = 0.1
    drain_seconds: float = 2.0      # clear unanswered work in this time
    hurry: float = 0.0              # instead: in this share of the time users accept (RouteCosts.patience). 0: off
    keep_seconds: float = 5.0       # give CPU back only after this long without needing it, so that it isn't changed every second
    _asked: list[tuple[float, float]] = field(default_factory=list, init=False)

    def size(self, now: float, asked: float, waiting: float, ready: int, costs: RouteCosts) -> float:
        """asked: cores to serve what arrives. waiting: core-seconds of unanswered work."""
        need = (asked + waiting / (self.hurry * costs.patience if self.hurry else self.drain_seconds)) / (max(1, ready) * costs.pod_cores)
        times = max(1.0, min(self.most, costs.top_up, math.ceil(need / self.step - 1e-9) * self.step))
        self._asked = [(t, x) for t, x in self._asked if now - t < self.keep_seconds] + [(now, times)]
        return max(x for _, x in self._asked)


@dataclass(frozen=True)
class Waits:
    """Pods for how long requests wait, not for how full pods are (docs/NEW_IDEAS.md). Nothing here belongs to one application.

    Requests arrive at random moments and cost different amounts, so one pod that is 75% busy with a few heavy requests keeps many of them
    waiting, while ten pods 75% busy with thousands of light ones keep hardly any. What is needed is known before launch: how often each kind is asked for, what it costs, and
    how long its users accept to wait. The chance of waiting too long is the textbook one for several servers (Erlang's C formula with
    Allen and Cunneen's correction for unequal requests). It is averaged over the crowds that may be there when a new pod is ready.
    """

    late: float = 0.1                       # this share of requests may be late
    room: float = 7.0                       # CPU for a crowd this many times the average miss above the forecast, whatever the chance says
    busy_cost: float = 1.2                  # a request costs this much more in a pod that is nearly full
    accept: dict[str, float] = field(default_factory=dict)      # seconds users accept for each kind. Others: 1 s, or 2.5 times what it takes alone
    spread: tuple[float, ...] = tuple(1.25 * NormalDist().inv_cdf((i + 0.5) / 15) for i in range(15))   # crowds, in average misses

    def chance(self, rates: dict[str, float], costs: RouteCosts, pods: int, times: float) -> float:
        """How likely a request waits too long with this many pods, when `times` as many requests come."""
        lane = min(1.0, costs.pod_cores)    # a request uses at most one processor; a larger pod works on several at once
        kinds = [(v * times, costs.cpu_seconds[r] * costs.factor(pods) * self.busy_cost / lane, r) for r, v in rates.items() if v > 0 and costs.cpu_seconds[r] > 1e-5]
        often, load, lanes = sum(v for v, _, _ in kinds), sum(v * x for v, x, _ in kinds), max(1, int(pods * costs.pod_cores / lane + 1e-9))
        if not load:
            return 0.0
        if load >= 0.999 * lanes:
            return 1.0
        mean, free = load / often, 1.0
        unequal = sum(v * x * x for v, x, _ in kinds) / often / mean**2        # 1 if all cost the same
        for n in range(1, lanes + 1):
            free = load * free / (n + load * free)
        waits = free / (1 - load / lanes * (1 - free))
        spare = []
        for _, x, r in kinds:
            most = self.accept.get(r, max(1.0, 2.5 * x / self.busy_cost))
            spare.append(max(0.25 * most, most - x))
        return waits * math.exp(-2 * (lanes - load) * min(spare) / (unequal * mean))

    def pods(self, rates: dict[str, float], soon: float, miss: float, most: float, costs: RouteCosts, n_max: int) -> int:
        """rates: now, or what is expected at the busiest moment if nobody is there. soon: requests/s forecast. miss: by how much that is usually too low. most: the largest crowd to plan for."""
        now = sum(rates.values())
        most = max(most, now)
        crowds = [min(most, max(0.0, soon + miss * x)) / now for x in self.spread]
        top = min(most, soon + self.room * miss) / now
        n = max(1, math.ceil(costs.pods_for(costs.demand(rates) * top, 1.0, n_max) - 1e-9))
        while n < n_max and sum(self.chance(rates, costs, n, x) for x in crowds) > self.late * len(crowds):
            n += 1
        return min(n, n_max)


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
    learner: CostLearner | None = None
    relief: FullPods | None = None      # one more pod, kept for the hold time, when all pods are full
    # The next four are the CPU fix (docs/CPU_FIX.md). As they stand here they change nothing; steady() sets them.
    trend_readings: int = 1         # compare this many readings with as many before them, not one with one
    damping_seconds: float = 0.0    # a rise is expected to fade this fast (0: to last through start-up)
    hold_startups: float = 0.0      # keep pods for this many start-up times (0: limits.hold_seconds)
    forecast_expires: bool = False  # a pod only the forecast asked for goes if demand hasn't followed once it is ready
    memory_fill: float = 0.75
    plan: LaunchPlan | None = None
    crowd: Crowd | None = None
    outgrow: float | None = None    # when more users come than expected, expect this share more than are here (None: keep to what was expected)
    top_up: TopUp | None = None
    lean: bool = False              # a crowd expected to shrink needs fewer pods already, if more CPU can carry the running ones until then
    misses: Misses | None = None    # learn the plan's spare room from the forecast's own misses, instead of LaunchPlan.rise
    busiest: dict[str, float] | None = None     # price every request as slow as at this moment (None: as measured for the pods there are)
    waits: Waits | None = None      # decide by waiting instead of by full pods
    startup_seconds: float = field(init=False)
    _growth: float = field(default=1.0, init=False)
    _crowds: list[float] = field(default_factory=list, init=False)
    _last_time: float | None = field(default=None, init=False)
    _past: list[tuple[float, dict[str, float]]] = field(default_factory=list, init=False)
    _expected: list[tuple[float, int]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.startup_seconds = self.costs.startup_seconds
        self.use(self.costs)

    def use(self, costs: RouteCosts) -> None:
        """Costs measured before release. Again when a new version is released."""
        self.costs = costs.at_busiest(self.busiest, self.limits.n_max) if self.busiest else costs

    @classmethod
    def steady(cls, costs: RouteCosts, **settings: object) -> DayZeroPolicy:
        """The method after the CPU fix. The numbers are the same for every application."""
        return cls(costs, **{"fill": 0.85, "chance": 2.0, "trend_readings": 2, "damping_seconds": 20.0, "hold_startups": 3.0,
                             "forecast_expires": True, **settings})  # type: ignore[arg-type]

    @classmethod
    def planned(cls, costs: RouteCosts, peak_rates: dict[str, float], **settings: object) -> DayZeroPolicy:
        """steady() with a launch plan, and with demand and its trend read from the whole crowd (docs/LAUNCH_PLAN.md)."""
        policy = cls.steady(costs, **{"plan": LaunchPlan(peak_rates), "crowd": Crowd(peak_rates), "forecast": False, "hold_startups": 0.0,
                                      "fill": 1.0, **settings})
        policy.limits.hold_seconds = 30.0       # the plan keeps the spare pods, so others can go sooner
        return policy

    @classmethod
    def elastic(cls, costs: RouteCosts, peak_rates: dict[str, float], trust: float = 0.8, **settings: object) -> DayZeroPolicy:
        """planned(), but running pods get more CPU during a rush, and the expected users are only a first guess (docs/METHOD_SEARCH.md).
        `trust`: plan for this share of the guess. If more come, the plan grows with them."""
        guess = {r: v * trust for r, v in peak_rates.items()}
        policy = cls.planned(costs, guess, **{"plan": LaunchPlan(guess, share=0.5, rise=0.002), "crowd": Crowd(guess, damping_seconds=5.0),
                                              "outgrow": 0.1, "top_up": TopUp(), **settings})
        policy.limits.hold_seconds = 20.0
        return policy

    @classmethod
    def seeded(cls, costs: RouteCosts, peak_rates: dict[str, float], top_up: bool = True, trust: float = 0.8,
               **settings: object) -> DayZeroPolicy:
        """One forecast, seeded before launch and corrected by live traffic (docs/NOVELTY.md). Before launch: expected users, their usual requests, what
        each costs and the start-up time. From live traffic: more users, the real mix, and how far the forecast is usually off.
        `top_up` is a borrowed helper: with it running pods can get more CPU for a moment, so the forecast keeps less room and pods go sooner.
        When work is waiting, it clears it in half the time users accept (docs/STRESS_AND_CLUMPS.md).
        It multiplies only pods that are there, so then the number of pods to launch with is also the fewest ever kept.
        `trust`: plan for this share of the expected users. Too few planned costs little, because the plan grows as soon as more come; too many
        costs CPU for as long as the service runs."""
        peak_rates = {r: v * trust for r, v in peak_rates.items()}
        misses = settings.pop("misses", Misses(times=2.5 if top_up else 3.5))
        launch = misses.times * misses.first * math.sqrt((costs.startup_seconds + cls.interval_seconds) / 20.0) if top_up and misses else 0.0
        policy = cls.planned(costs, peak_rates, **{"plan": LaunchPlan(peak_rates, share=launch, rise=0.0), "misses": misses, "busiest": peak_rates,
                                                   "crowd": Crowd(peak_rates, damping_seconds=4.0, weigh=True), "outgrow": 0.1, "lean": True,
                                                   "top_up": TopUp(hurry=0.5) if top_up else None,
                                                   **settings})
        policy.limits.hold_seconds = 20.0 if top_up else 30.0
        return policy

    @classmethod
    def on_time(cls, costs: RouteCosts, peak_rates: dict[str, float], users_known: bool = True, waits: Waits | None = None, **settings: object) -> DayZeroPolicy:
        """Pods for how long requests wait, without extra CPU for running pods (docs/NEW_IDEAS.md). The forecast and its misses are those of seeded().
        users_known: False if nobody knows how many users to expect. Then only the shares in peak_rates count, and the plan begins with the crowd that fills one pod."""
        if not users_known:
            one = costs.demand(peak_rates) / costs.pod_cores
            peak_rates = {r: v / max(one, 1e-9) for r, v in peak_rates.items()}
        return cls.seeded(costs, peak_rates, top_up=False, trust=1.0, **{"misses": Misses(times=1.0), "waits": waits or Waits(), **settings})

    def cpu_now(self, now: float, rates: dict[str, float], waiting: dict[str, float], ready: int) -> float:
        """How many times its usual CPU each ready pod should have. rates: of the last few seconds. waiting: requests not yet answered."""
        if not self.top_up:
            return 1.0
        slower = self.costs.factor(ready)       # the same request takes more CPU when more pods are running
        if self.top_up.hurry:       # requests being worked on as usual aren't a queue: v a second, for cost / pod_cores seconds each
            prices = self.prices.cpu_seconds
            waiting = {r: max(0.0, n - rates.get(r, 0.0) * prices.get(r, 0.0) * slower / self.costs.pod_cores) for r, n in waiting.items()}
        return self.top_up.size(now, self.prices.demand(rates) * max(1.0, self._growth) * slower, self.prices.demand(waiting) * slower, ready, self.costs)

    @property
    def most_cores(self) -> float:
        """The most CPU one pod can use, with the top-up if there is one. Only a pod that uses all of this is full."""
        return self.costs.pod_cores * (min(self.top_up.most, self.costs.top_up) if self.top_up else 1.0)

    def _expect_more(self, users: float) -> None:
        """More came than expected: plan for them, and a little more. Three readings together, so that one odd count changes nothing."""
        self._crowds = [*self._crowds, users][-3:]
        most = sum(self.plan.peak_rates.values())
        now = sum(self._crowds) / len(self._crowds) * (1 + self.outgrow)
        if now > most:
            self.plan = replace(self.plan, peak_rates={r: v * now / most for r, v in self.plan.peak_rates.items()})
            if self.crowd:
                self.crowd.peak_rates = self.plan.peak_rates

    def observe_startup(self, seconds: float) -> None:
        g = self.startup_gamma
        self.startup_seconds = (1 - g) * self.startup_seconds + g * seconds

    def _mean(self, readings: list[tuple[float, dict[str, float]]]) -> tuple[float, float, float]:
        """(cores, their variance if arrivals are random, seconds) over some readings, priced at today's costs, so that a release is
        not read as growth. A count of n random arrivals varies by about sqrt(n), so a few heavy requests jump around and thousands
        of light ones don't."""
        cost, seconds = self.prices.cpu_seconds, sum(dt for dt, _ in readings)
        cores = sum(dt * v * cost.get(r, 0.0) for dt, rates in readings for r, v in rates.items() if v > 0) / seconds
        square = sum(dt * v * cost.get(r, 0.0) ** 2 for dt, rates in readings for r, v in rates.items() if v > 0) / seconds
        return cores, square / seconds, seconds

    @property
    def prices(self) -> RouteCosts:
        return self.learner.apply(self.costs) if self.learner else self.costs

    def _coming(self) -> float:
        """Extra cores expected by the time a pod asked for now can serve. 0 without a rise that is large and not just chance."""
        n = min(self.trend_readings, len(self._past) // 2)
        if not self.forecast or not n:
            return 0.0
        now, spread, seconds = self._mean(self._past[-n:])
        before, spread_before, _ = self._mean(self._past[-2 * n:-n])
        rise = now - before
        if rise <= max(self.growth_threshold * now, self.chance * math.sqrt(spread + spread_before)):
            return 0.0
        # A pod asked for now serves after start-up, and the next chance to ask is one interval away.
        ahead = self.startup_seconds + self.interval_seconds
        if self.damping_seconds:
            ahead = self.damping_seconds * (1 - math.exp(-ahead / self.damping_seconds))
        return rise / seconds * ahead

    def _need(self, demand: float) -> float:
        correction = self.check.correction if self.check else 1.0
        return self.costs.pods_for(demand * correction, self.fill, self.limits.n_max)

    def decide(
        self, now: float, rates: dict[str, float], current: int, full: bool = False, drowning: bool = False
    ) -> dict[str, float | int]:
        lead, growth = self.startup_seconds + self.interval_seconds, 1.0
        if self.plan and self.outgrow is not None:
            self._expect_more(sum(rates.values()))
        plan, users = self.plan, sum(rates.values())
        if self.crowd:
            seconds = now - self._last_time if self._last_time is not None and now > self._last_time else self.interval_seconds
            rates, growth = self.crowd.read(seconds, rates, lead)
            if self.misses:
                room = self.misses.room(now, seconds, users, self.crowd.soon, sum(plan.peak_rates.values()), lead)
                plan = replace(plan, rise=room / lead)
        self._growth = growth
        if self.waits:
            return self._decide_by_waiting(now, rates, users, room * sum(plan.peak_rates.values()), current, full or drowning)
        demand = self.prices.demand(rates)
        if self._last_time is None:
            self._past = [(self.interval_seconds, dict(rates))]
        elif now > self._last_time:
            self._past = [*self._past, (now - self._last_time, dict(rates))][-2 * self.trend_readings:]
        expected = demand + self._coming()
        self._last_time = now
        if self.hold_startups:
            self.limits.hold_seconds = max(15.0, self.hold_startups * self.startup_seconds)
        if full and self.check and demand > 0:
            # Raise the costs until this demand asks for one more pod, so that it also stays.
            top = min(current + 1, self.limits.n_max)
            covered = top * self.costs.pod_cores * self.fill / self.costs.factor(top)
            self.check.correction = min(self.check.most, max(self.check.correction, covered / demand))
        memory = self.costs.pods_for_memory(rates, self.memory_fill)
        # Growth needs no spare room on top: it is for the seconds until new pods are ready, like the plan.
        planned = plan.pods({r: v * growth for r, v in rates.items()}, lead, self.prices, self.limits.n_max) if plan else 0.0
        ease = max(min(1.0, growth), 1 / max(1.0, self.most_cores / self.costs.pod_cores)) if self.lean else 1.0
        need = self.combine(self._need(demand * ease), memory)
        soon = need if expected == demand else self.combine(self._need(expected * ease), memory * expected / demand if demand else memory)
        more = max(min(current + 1, self.limits.n_max) if drowning else 0, min(self.limits.n_max, math.ceil(planned - 1e-9)))
        if self.forecast_expires:
            pods = max(self.limits.settle(now, need, current, more), self._ahead(now, soon, expected > demand, current))
        else:
            pods = self.limits.settle(now, soon, current, more)
        if full and self._need(demand) > current:
            pods = max(pods, min(current + 1, self.limits.n_max))      # the 10% tolerance must not hide it
        decision: dict[str, float | int] = {"demand_cores": demand, "expected_cores": expected, "pods": pods}
        if self.plan:
            decision.update(planned_pods=planned, growth=round(growth, 3))
        if self.misses:
            decision.update(average_miss=round(self.misses.average, 4))
        if self.costs.pod_memory_mb is not None:
            decision.update(memory_pods=memory)
        if self.learner:
            decision.update(times={r: round(x, 3) for r, x in self.learner.times.items()})
        if self.relief:
            decision.update(drowning=int(drowning))
        if self.check:
            decision.update(correction=self.check.correction, full=int(full))
        return decision

    def _decide_by_waiting(self, now: float, rates: dict[str, float], users: float, miss: float, current: int, full: bool) -> dict[str, float | int]:
        self._last_time, most = now, sum(self.plan.peak_rates.values())
        likely, soon = (rates, self.crowd.soon) if users > 0 else (self.plan.peak_rates, 0.0)
        pods = self.waits.pods(likely, soon, miss, most, self.prices, self.limits.n_max)
        pods = max(pods, math.ceil(self.costs.pods_for_memory(rates, self.memory_fill) - 1e-9), min(current + 1, self.limits.n_max) if full else 0)
        pods = self.limits.settle(now, 0.0, current, pods)
        return {"demand_cores": self.prices.demand(rates), "pods": pods, "soon": round(soon, 2), "average_miss": round(miss, 3), "full": int(full)}

    @staticmethod
    def combine(cpu_pods: float, memory_pods: float) -> float:
        """The scarcer resource decides. So one shortage is enough to add pods, and pods go only when neither needs them.
        There are no weights to set for each application: an average would let idle CPU hide a memory shortage."""
        return max(cpu_pods, memory_pods)

    def _ahead(self, now: float, pods_needed: float, rising: bool, current: int) -> int:
        """Pods asked for by the forecast, kept until they have had time to start and be used."""
        self._expected = [(t, n) for t, n in self._expected if now - t < self.startup_seconds + 2 * self.interval_seconds]
        if rising:
            self._expected.append((now, self.limits.whole(pods_needed, current)))
        return max((n for _, n in self._expected), default=0)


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
        self._pods: dict[str, object] = {}
        self._sizes: dict[str, str] = {}        # CPU each pod was last given
        self._arrivals: list[tuple[float, dict[str, float]]] = []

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
            self.policy.use(RouteCosts.load(self.costs_path))
            self._costs_text = text
            for part in (self.policy.check, self.policy.learner):
                if part:
                    part.forget()
            self.log("costs_loaded", costs=self.policy.costs.cpu_seconds)

    def _time_new_pods(self) -> None:
        """Learn start-up time from pods as they become ready, without waiting for them."""
        pods = self.core.list_namespaced_pod(  # type: ignore[attr-defined]
            self.namespace, label_selector=self.label_selector
        ).items
        ready = self._pods = {p.metadata.name: p for p in pods if _ready_at(p) is not None}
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

    def top_up(self) -> None:
        """Change the CPU of running pods in place (Kubernetes 1.35 or later). A pod that starts later begins with its usual CPU."""
        page, now = self.fetch(self.metrics_url), self.clock()
        counts, window = parse_arrivals(page), self.policy.interval_seconds
        # As many seconds back as one decision looks, so that a single second's luck doesn't count for more.
        self._arrivals = [x for x in self._arrivals if now - x[0] <= window + 0.5] + [(now, counts)]
        then, before = self._arrivals[0]
        if now <= then or not self._ready:
            return
        rates = {r: max(0.0, n - before.get(r, 0.0)) / (now - then) for r, n in counts.items()}
        times = self.policy.cpu_now(now, rates, parse_open(page), len(self._ready))
        want = f"{round(1000 * self.policy.costs.pod_cores * times)}m"
        self._sizes = {n: v for n, v in self._sizes.items() if n in self._ready}
        for name in sorted(self._ready):
            pod = self._pods[name].spec.containers[0]
            limits, requests = pod.resources.limits, pod.resources.requests or {}
            if round(1000 * cores(self._sizes.get(name, limits["cpu"]))) == round(1000 * cores(want)):
                continue
            size = {"limits": {"cpu": want}}
            if requests.get("cpu") == limits["cpu"]:        # a pod that reserves all it may use has to go on doing so
                size["requests"] = {"cpu": want}
            try:
                self.core.patch_namespaced_pod_resize(  # type: ignore[attr-defined]
                    name, self.namespace, {"spec": {"containers": [{"name": pod.name, "resources": size}]}})
                self._sizes[name] = want
                self.log("top_up", pod=name, cpu=want)
            except Exception as exc:        # a full node, or a pod that has just gone: the others still get theirs
                self.log("top_up_error", pod=name, error=f"{type(exc).__name__}: {exc}")

    def _live(self, now: float, page: str, current: int) -> tuple[bool, bool]:
        """(live check says full, relief says full), and learning costs. If CPU can't be read, scaling goes on without them."""
        if self.policy.check is None and self.policy.learner is None and self.policy.relief is None:
            return False, False
        try:
            items = self.metrics.list_namespaced_custom_object(  # type: ignore[attr-defined]
                "metrics.k8s.io", "v1beta1", self.namespace, "pods", label_selector=self.label_selector
            )["items"]
            if not items:
                return False, False
            use = {i["metadata"]["name"]: sum(cores(c["usage"]["cpu"]) for c in i["containers"]) for i in items}
            reading = (max(i["timestamp"] for i in items), use)
            if self.policy.learner:
                self.policy.learner.observe(now, self._ready, reading, parse_answered(page), self.policy.costs)
            full = self.policy.check is not None and self.policy.check.observe(
                now, self._ready, current, reading, parse_answered(page), self.policy.costs
            )
            relief = self.policy.relief
            return full, relief is not None and relief.observe(now, self._ready, current, reading, self.policy.most_cores)
        except Exception as exc:
            self.log("check_error", error=f"{type(exc).__name__}: {exc}")
            return False, False

    def watch(self) -> None:
        """Instead of tick(), when another autoscaler decides the number of pods and only top_up() is ours."""
        self._time_new_pods()
        self.log("decision", ready=len(self._ready))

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
        decision = self.policy.decide(now, rates, current, *self._live(now, page, current))
        changed = decision["pods"] != current
        if changed:
            self.apps.patch_namespaced_deployment_scale(  # type: ignore[attr-defined]
                name=self.deployment,
                namespace=self.namespace,
                body={"spec": {"replicas": decision["pods"]}},
            )
        self.log("decision", rates=rates, current=current, **decision)
        # Learning start-up time comes after scaling, so it never delays or blocks it.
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
            while self.policy.top_up and self.policy.costs.top_up > 1 and due - self.clock() > 1:
                time.sleep(1)
                try:
                    self.top_up()
                except Exception as exc:
                    self.log("tick_error", error=f"{type(exc).__name__}: {exc}")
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
    parser.add_argument("--fill", type=float, help="share of each pod to use")
    parser.add_argument("--max-pods", type=int, default=12)
    parser.add_argument("--no-forecast", action="store_true", help="react to current demand only")
    parser.add_argument("--live-check", action="store_true", help="raise the costs when live CPU shows they are too low")
    parser.add_argument("--steady", action="store_true", help="the CPU fix; --fill then defaults to 0.85")
    parser.add_argument("--learn-costs", action="store_true", help="learn from live CPU what each route costs")
    return parser


def main(argv: list[str] | None = None) -> int:
    from kubernetes import client, config

    args = build_parser().parse_args(argv)
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    policy = (DayZeroPolicy.steady if args.steady else DayZeroPolicy)(
        RouteCosts.load(args.costs),
        fill=args.fill or (0.85 if args.steady else 0.75),
        forecast=not args.no_forecast,
        limits=ReplicaLimits(n_max=args.max_pods),
        check=LiveCheck() if args.live_check else None,
        learner=CostLearner() if args.learn_costs else None,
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
