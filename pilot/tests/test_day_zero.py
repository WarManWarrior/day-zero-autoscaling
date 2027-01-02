"""Unit tests for the day-zero controller (no Kubernetes or HAProxy)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "controllers"))
from day_zero import (
    DayZeroController,
    DayZeroPolicy, FullPods,
    ReplicaLimits,
    RouteCosts,
    Waits,
    parse_arrivals,
)

COSTS = RouteCosts({"r_a": 0.001, "r_b": 0.004}, pod_cores=0.5, startup_seconds=15.0)


def _policy(**kwargs) -> DayZeroPolicy:
    return DayZeroPolicy(COSTS, **kwargs)


def test_parse_counts_arrivals_not_finished_requests() -> None:
    text = (
        "# TYPE haproxy_backend_sessions_total counter\n"
        'haproxy_backend_sessions_total{proxy="r_a"} 20\n'
        'haproxy_backend_sessions_total{proxy="other"} 9\n'
        'haproxy_backend_http_requests_total{proxy="r_a"} 4\n'
    )
    assert parse_arrivals(text) == {"r_a": 20.0}


def test_first_reading_with_traffic_scales() -> None:
    policy = _policy(forecast=False)
    # 1,000 x 1 ms + 250 x 4 ms = 2 cores; 2 / (0.5 x 0.75) = 5.3 pods
    decision = policy.decide(0.0, {"r_a": 1000.0, "r_b": 250.0}, current=1)
    assert decision["demand_cores"] == pytest.approx(2.0)
    assert decision["pods"] == 6


def test_growth_is_projected_over_startup_plus_one_interval() -> None:
    policy = _policy()
    policy.decide(0.0, {"r_a": 100.0}, current=1)
    decision = policy.decide(5.0, {"r_a": 200.0}, current=1)
    # +0.1 core in 5 s, projected 20 s ahead: 0.2 + 0.02 x 20
    assert decision["expected_cores"] == pytest.approx(0.6)


def test_small_changes_and_falls_are_not_projected() -> None:
    policy = _policy()
    policy.decide(0.0, {"r_a": 1000.0}, current=3)
    assert policy.decide(5.0, {"r_a": 1100.0}, current=3)["expected_cores"] == pytest.approx(1.1)
    assert policy.decide(10.0, {"r_a": 500.0}, current=3)["expected_cores"] == pytest.approx(0.5)


def test_costlier_release_raises_demand_but_is_not_growth() -> None:
    policy = _policy()
    policy.decide(0.0, {"r_a": 1000.0}, current=3)
    policy.costs = RouteCosts({"r_a": 0.002, "r_b": 0.004}, 0.5, 15.0)
    decision = policy.decide(5.0, {"r_a": 1000.0}, current=3)
    assert decision["expected_cores"] == decision["demand_cores"] == pytest.approx(2.0)
    assert decision["pods"] == 6


def test_unmeasured_route_is_an_error_not_a_guess() -> None:
    with pytest.raises(KeyError, match="r_new"):
        _policy().decide(0.0, {"r_new": 1.0}, current=1)


def test_limits_tolerance_cap_and_hold() -> None:
    limits = ReplicaLimits(n_max=12, hold_seconds=60.0)
    assert limits.settle(0.0, 5.4, current=5) == 5  # within 10%
    assert limits.settle(5.0, 40.0, current=5) == 12
    assert limits.settle(10.0, 2.0, current=12) == 12  # 12 was wanted 5 s ago
    assert limits.settle(64.0, 2.0, current=12) == 12
    assert limits.settle(66.0, 2.0, current=12) == 2
    assert limits.settle(200.0, 0.0, current=2) == 1
    assert ReplicaLimits().settle(0.0, 3.0000000000001, current=1) == 3


class _Cluster:
    def __init__(self) -> None:
        self.replicas = 1
        self.pods: list[SimpleNamespace] = []

    def read_namespaced_deployment(self, name, namespace):
        return SimpleNamespace(spec=SimpleNamespace(replicas=self.replicas))

    def patch_namespaced_deployment_scale(self, name, namespace, body):
        self.replicas = body["spec"]["replicas"]

    def list_namespaced_pod(self, namespace, label_selector=None):
        return SimpleNamespace(items=self.pods)

    def add_pod(self, name: str, seconds: float | None) -> None:
        born = datetime(2026, 1, 1, tzinfo=UTC)
        ready = [] if seconds is None else [
            SimpleNamespace(
                type="Ready", status="True", last_transition_time=born + timedelta(seconds=seconds)
            )
        ]
        self.pods.append(
            SimpleNamespace(
                metadata=SimpleNamespace(name=name, creation_timestamp=born),
                status=SimpleNamespace(conditions=ready),
            )
        )


@pytest.fixture
def rig(tmp_path):
    path = tmp_path / "costs.json"

    def write(cost: float) -> None:
        path.write_text(
            json.dumps({"cpu_seconds": {"r_a": cost}, "pod_cores": 0.5, "startup_seconds": 15}),
            encoding="utf-8",
        )

    write(0.001)
    cluster, now, count = _Cluster(), [0.0], [0.0]
    controller = DayZeroController(
        DayZeroPolicy(RouteCosts.load(path), forecast=False),
        costs_path=path, metrics_url="x", namespace="n", deployment="d", label_selector="s",
        core_api=cluster, apps_api=cluster, clock=lambda: now[0],
        fetch=lambda url: f'haproxy_backend_sessions_total{{proxy="r_a"}} {count[0]}\n',
    )

    def step(requests: float) -> int | None:
        now[0] += 5.0
        count[0] += requests
        return controller.tick()

    return SimpleNamespace(
        controller=controller, cluster=cluster, step=step, write=write, count=count
    )


def test_scales_while_pods_are_still_starting(rig) -> None:
    rig.cluster.add_pod("first", 15.0)
    assert rig.step(0) is None  # the first scrape only sets the starting count
    assert rig.step(5000) == 3  # 1 core
    rig.cluster.add_pod("starting", None)
    assert rig.step(10000) == 6  # 2 cores, decided before that pod is ready


def test_reloads_costs_and_survives_counter_reset(rig) -> None:
    rig.step(0)
    assert rig.step(5000) == 3
    rig.write(0.002)
    assert rig.step(5000) == 6
    rig.count[0] = 0
    assert rig.step(5000) is None
    assert rig.cluster.replicas == 6


def test_learns_startup_time_only_from_new_pods(rig) -> None:
    rig.cluster.add_pod("already-there", 99.0)
    rig.step(0)
    rig.step(0)
    assert rig.controller.policy.startup_seconds == 15.0
    rig.cluster.add_pod("new", 25.0)
    rig.step(0)
    rig.step(0)
    assert rig.controller.policy.startup_seconds == pytest.approx(17.0)


def test_rejects_costs_that_are_not_positive(rig) -> None:
    rig.write(0.0)
    with pytest.raises(ValueError, match="positive"):
        rig.step(0)


def test_relief_reads_live_cpu_through_the_controller(rig) -> None:
    """The count asks for one pod, the live reading shows it full: one more, and no errors on the way."""
    n, use = [0], {"first": "499m"}

    class Metrics:
        def list_namespaced_custom_object(self, *a, **k):
            n[0] += 1
            return {"items": [{"metadata": {"name": p}, "timestamp": str(n[0]), "containers": [{"usage": {"cpu": c}}]} for p, c in use.items()]}

    errors = []
    rig.controller.metrics, rig.controller.policy.relief = Metrics(), FullPods()
    rig.controller.log = lambda event, **d: errors.append(d) if "error" in event else None
    rig.cluster.add_pod("first", 1.0)
    changes = [rig.step(500) for _ in range(8)]
    assert 2 in changes and changes.index(2) >= 4 and not errors          # not before the pod had been ready for 15 s


def test_top_up_resizes_ready_pods_once_and_goes_on_after_a_refusal(tmp_path) -> None:
    costs = tmp_path / "costs.json"
    costs.write_text(json.dumps({"cpu_seconds": {"r_a": 0.01}, "pod_cores": 0.5, "startup_seconds": 15, "top_up": 2}))
    clock, page, calls = [0.0], [0, 0], []

    def pod(name, requests):
        size = SimpleNamespace(limits={"cpu": "500m"}, requests={"cpu": requests})
        return SimpleNamespace(spec=SimpleNamespace(containers=[SimpleNamespace(name="main", resources=size)]))

    def resize(name, namespace, body):
        calls.append((name, body["spec"]["containers"][0]["resources"]))
        if name == "c":
            raise RuntimeError("node is full")

    controller = DayZeroController(
        DayZeroPolicy.elastic(RouteCosts.load(costs), {"r_a": 100}), costs_path=costs, metrics_url="", namespace="n", deployment="d", label_selector="",
        core_api=SimpleNamespace(patch_namespaced_pod_resize=resize), apps_api=None, clock=lambda: clock[0],
        fetch=lambda url: f'haproxy_backend_sessions_total{{proxy="r_a"}} {page[0]}\nhaproxy_backend_current_sessions{{proxy="r_a"}} {page[1]}\n')
    controller._pods = {"a": pod("a", "50m"), "b": pod("b", "500m"), "c": pod("c", "50m")}
    controller._ready = frozenset("abc")
    controller.top_up()
    assert calls == []                                          # one count is no rate yet
    clock[0], page[:] = 1.0, [195, 0]                           # 1.95 cores on three pods of 0.5
    controller.top_up()
    more = {"cpu": "650m"}
    assert calls == [("a", {"limits": more}), ("b", {"limits": more, "requests": more}), ("c", {"limits": more})]
    clock[0], page[:] = 2.0, [390, 0]
    controller.top_up()
    assert [c[0] for c in calls[3:]] == ["c"]                   # only the one that was refused is asked again


def test_chance_of_waiting_matches_the_textbook() -> None:
    def chance(cost, rate, pods, accept=1.0, cores=1.0, **more):
        return Waits(busy_cost=1.0, accept={"r": accept}).chance({"r": rate, **more}, RouteCosts({"r": cost, **dict.fromkeys(more, 0.01)}, cores, 15.0), pods, 1.0)

    # One server, 50% busy, 0.1 s each, all alike: half of them wait, longer than 0.9 s with probability exp(-2 * 0.5 * 0.9 / 0.1)
    assert chance(0.1, 5, 1) == pytest.approx(0.5 * 2.718281828**-9, rel=1e-6)
    assert chance(0.1, 11, 1) == 1.0 and chance(0.1, 0, 1) == 0.0
    assert chance(0.1, 11, 2) < 1
    assert chance(0.1, 8, 4, cores=0.25) > chance(0.1, 8, 1, accept=1.0)       # four slow pods: each request takes 0.4 s
    assert chance(0.3, 2.5, 1, other=10) > chance(0.3, 2.5, 1)


def test_heavy_requests_get_emptier_pods_than_light_ones() -> None:
    waits = Waits()
    light, heavy = (RouteCosts({"r": x}, 0.5, 15.0) for x in (0.002, 0.2))
    assert light.demand({"r": 200}) == heavy.demand({"r": 2})
    need = [waits.pods({"r": v}, v, 0.0, v, c, 20) for v, c in ((200, light), (2, heavy))]
    assert need[0] < need[1]
    assert waits.pods({"r": 2}, 2, 1.0, 9, heavy, 20) > need[1]                 # a forecast that misses more needs more
    assert waits.pods({"r": 2}, 2, 1.0, 9, heavy, 3) == 3


def test_on_time_scales_up_and_down_without_a_number_of_users() -> None:
    told, blind = (DayZeroPolicy.on_time(COSTS, {"r_a": 300, "r_b": 200}, users_known=x, limits=ReplicaLimits(n_max=20)) for x in (True, False))
    none = {"r_a": 0.0, "r_b": 0.0}
    assert told.decide(0, none, 1)["pods"] > blind.decide(0, none, 1)["pods"] == 1
    assert told.top_up is None
    now, pods = 0.0, 1
    for share in [*(x / 12 for x in range(13)), *[1.0] * 12]:
        now += 5
        pods = blind.decide(now, {"r_a": 300 * share, "r_b": 200 * share}, pods)["pods"]
    assert pods * 0.5 > COSTS.demand({"r_a": 300, "r_b": 200})
    for _ in range(40):
        now += 5
        pods = blind.decide(now, none, pods)["pods"]
    assert pods <= 2            # a crowd that came once may come back
