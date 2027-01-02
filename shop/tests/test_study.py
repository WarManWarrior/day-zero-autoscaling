"""The real-traffic study on the shop: its cost table, the competitors' settings, scoring and verdict. No cluster needed."""
import csv
import json
import sys
from pathlib import Path

import pytest

SHOP = Path(__file__).parents[1]
sys.path[:0] = [str(SHOP), str(SHOP / "study"), str(SHOP.parent / "pilot/controllers")]
import manifests  # noqa: E402
import scaler  # noqa: E402
import shop_study as study  # noqa: E402


def table():
    paths = list(study.path_shares())
    rows = [{"action": p, **{s: 2.0 for s in manifests.SERVICES}} for p in paths]
    calls = {p: {s: int(s == "storefront" or (s, p) == ("photos", "/photo")) for s in manifests.SERVICES} for p in paths}
    return study.combine(rows, calls, dict.fromkeys(manifests.SERVICES, 9.0))


def test_shares_cover_every_action_of_the_load_script():
    assert set(study.shares()) == set(study.ACTIONS)
    assert sum(study.shares().values()) == pytest.approx(1)


def test_an_action_costs_nothing_in_a_service_it_never_calls():
    photos = table()["photos"]["cpu_seconds"]
    assert photos["r_storefront_photo"] == pytest.approx(0.002)
    assert photos["r_storefront_home"] < 1e-6


def test_rate_target_is_three_quarters_of_what_a_pod_carries():
    c = table()["photos"]
    assert study.rate_target(c) == pytest.approx(0.75 * c["pod_cores"] / 0.002, rel=1e-3)


def test_costs_under_load_raise_the_estimate_and_lower_the_rate_target():
    before = table()["photos"]
    after = study.correct(before, 1.5)
    assert after["cpu_seconds"]["r_storefront_photo"] == pytest.approx(0.003)
    assert study.rate_target(after) == pytest.approx(study.rate_target(before) / 1.5)


def test_users_for_a_nearly_full_pod():
    assert study.users_to_fill(1.3, 600) == 280
    assert study.users_to_fill(0.3, 600) == 600            # can't fill it, so all of them


def test_every_service_gets_the_same_limits_from_both_ordinary_autoscalers():
    costs = {s: {**c, "cpu_per_own_request": 0.002} for s, c in table().items()}
    for arm, top in (("hpa_cpu", "maxReplicas"), ("hpa_rate", "maxReplicaCount")):
        made = list(study.scalers(arm, costs))
        assert [m["metadata"]["name"] for m in made] == list(manifests.SERVICES)
        assert {m["spec"][top] for m in made} == {study.MAX_PODS}


def test_our_autoscaler_sees_only_the_front_door():
    page = 'x{proxy="r_storefront_home"} 5\nx{proxy="r_catalog_search"} 9'
    assert scaler.front_door_only(page, "r_storefront_") == 'x{proxy="r_storefront_home"} 5\n'


@pytest.mark.parametrize("before, now, cost, trusted", [(0.2, 0.6, 0.9, False), (200, 600, 0.0009, True)])
def test_a_few_heavy_requests_are_not_a_trend(tmp_path, before, now, cost, trusted):
    """The same growth in CPU work: one report, then three, against a thousand light requests, then three thousand."""
    (tmp_path / "c.json").write_text(json.dumps({"cpu_seconds": {"r_a": cost}, "pod_cores": 0.5, "startup_seconds": 10}))
    policy = scaler.DayZeroPolicy(scaler.RouteCosts.load(tmp_path / "c.json"), **scaler.SETTINGS["ours"])
    policy.decide(0, {"r_a": before}, 1)
    d = policy.decide(5, {"r_a": now}, 1)
    assert (d["expected_cores"] > d["demand_cores"]) == trusted


def run(tmp, counts, held=1):
    """A made-up run: counts is {bin: (sent, poor)} of light requests, or {(bin, kind): ...}."""
    (tmp / "pattern.json").write_text(json.dumps({"knots": [[t, 10] for t in range(0, 605, 5)]}))
    counts = {k if isinstance(k, tuple) else (k, "light"): v for k, v in counts.items()}
    metrics = {f"{n}{{bin:{b},kind:{k}}}": {"values": {"count": v[i]}} for (b, k), v in counts.items() for i, n in enumerate(("sent", "poor"))}
    (tmp / "k6-summary.json").write_text(json.dumps({"metrics": metrics}))
    (tmp / "start.txt").write_text("1000")
    with (tmp / "pods.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["epoch", *(f"{s}_{k}" for s in manifests.SERVICES for k in ("held", "ready"))])
        out.writerows([1000 + t, *[held] * 24] for t in range(-2, 601))
    return tmp


def test_five_seconds_are_poor_above_the_limit_or_when_every_shopper_is_stuck(tmp_path):
    counts = {b: (100, 0) for b in range(120)}
    counts[3], counts[4] = (100, 5), (100, 6)           # exactly 5% is still fine
    del counts[7]                                       # 600 shoppers and no request at all
    counts[9, "heavy"], counts[10, "heavy"], counts[11, "login"] = (10, 1), (10, 2), (20, 2)   # few, but two poor ones count
    poor = study.poor_seconds(run(tmp_path, counts))
    assert [b for b, bad in enumerate(poor) if bad] == [4, 7, 10, 11]


def test_cpu_counts_every_held_pod_at_its_limit(tmp_path):
    seconds, cores = study.score(run(tmp_path, {b: (100, 0) for b in range(120)}, held=2))
    assert seconds == 0
    assert cores == pytest.approx(600 * 2 * sum(cpu for cpu, _, _ in manifests.SERVICES.values()) / 1000)


def data(ours, best, cpu=100):
    return {"ours": [(s, cpu) for s in ours], "reactive_costs": [(0, 1)] * 5, "hpa_cpu": [(500, 100)] * 5, "prophet": [(500, 100)] * 5,
            "hpa_rate": [(s, 100) for s in best]}


@pytest.mark.parametrize("ours, best, cpu, verdict", [
    ([20] * 5, [100] * 5, 110, "PASS"),
    ([20] * 5, [100] * 5, 111, "FAIL"),                 # too much CPU
    ([20, 20, 20, 20, 105], [100] * 5, 100, "FAIL"),    # lost a pattern
    ([75] * 5, [100] * 5, 100, "FAIL"),                 # only 25% less
    ([0] * 5, [100, 100, 100, 0, 0], 100, "PASS"),      # nobody was ever poor on two patterns
    ([0] * 5, [100, 100, 0, 0, 0], 100, "FAIL"),
])
def test_verdict(ours, best, cpu, verdict):
    assert study.decide(data(ours, best, cpu))[-1] == verdict


def test_use_of_each_pod_is_recorded_in_cores_and_megabytes():
    item = {"timestamp": "t", "metadata": {"name": "photos-1", "labels": {"app": "photos"}},
            "containers": [{"usage": {"cpu": "250m", "memory": "2048Ki"}}, {"usage": {"cpu": "1u", "memory": "1Mi"}}]}
    assert study.use_rows([item]) == [("t", "photos", "photos-1", 0.25, 3.0)]


def test_nothing_in_the_autoscaler_names_the_shop():
    code = Path(scaler.__file__).read_text().split('"""', 2)[2] + (Path(scaler.__file__).parents[2] / "pilot/controllers/day_zero.py").read_text()
    assert not [s for s in [*manifests.SERVICES, "shop"] if s in code.replace("r_storefront_", "")]


def test_relief_keeps_pods_and_costs_like_the_others(monkeypatch):
    made = {}

    class Controller:
        _http_get = None

        def __init__(self, policy, **kw):
            made["policy"] = policy

        def run(self):
            pass
    monkeypatch.setattr(scaler, "DayZeroController", Controller)
    costs = {"cpu_seconds": {"r_a": 0.01}, "pod_cores": 0.5, "startup_seconds": 8}
    a = type("A", (), {"max_pods": 8, "target": 0.95, "metrics_url": "", "namespace": "n", "front_door": "r_"})
    scaler.cost_based("relief_reactive", "s", costs, a, None, None, None)
    p = made["policy"]
    p.decide(0, {"r_a": 10}, 1)
    assert (p.fill, p.forecast, p.limits.hold_seconds, p.learner.low) == (0.95, False, 60.0, 1.0) and p.relief
    scaler.cost_based("steady", "s", costs, a, None, None, None)
    p = made["policy"]
    p.decide(0, {"r_a": 10}, 1)
    assert (p.limits.hold_seconds, p.learner.low, p.relief) == (24.0, 0.5, None)


def test_a_competitor_can_be_given_the_launch_plan():
    costs = json.loads(study.COSTS.read_text())
    least = lambda arm: {o["metadata"]["name"]: o["spec"].get("minReplicas", o["spec"].get("minReplicaCount")) for o in study.scalers(arm, costs)}  # noqa: E731
    assert set(least("hpa_rate").values()) == {1}
    assert {s for s, n in least("hpa_rate_plan").items() if n > 1} == {"storefront", "photos", "reports"} and least("hpa_cpu_plan") == least("hpa_rate_plan")


def test_planned_gets_the_plan_and_its_share(monkeypatch, tmp_path):
    made = {}
    monkeypatch.setattr(scaler, "DayZeroController", type("C", (), {"_http_get": None, "__init__": lambda s, policy, **kw: made.update(p=policy), "run": lambda s: None}))
    (tmp_path / "peak.json").write_text(json.dumps(study.peak_rates()))
    costs = json.loads(study.COSTS.read_text())
    pods = {}
    for share in (0.3, 0.6):
        a = type("A", (), {"max_pods": 8, "target": share, "metrics_url": "", "namespace": "n", "front_door": "r_", "peak_rates": tmp_path / "peak.json"})
        for s, c in costs.items():
            scaler.cost_based("planned", s, c, a, None, None, None)
            pods[share, s] = made["p"].decide(0, dict.fromkeys(c["cpu_seconds"], 0.0), 1)["pods"]
    assert {s for s in costs if pods[0.3, s] > 1} == set()
    assert {s for s in costs if pods[0.6, s] > 1} == {"storefront", "photos", "reports"}


def test_extra_cpu_counts_until_it_is_given_back():
    pod = {"spec": {"containers": [{"resources": {"limits": {"cpu": "500m"}}}]}, "status": {}}
    assert study.millicores(pod) == 500
    pod["status"] = {"containerStatuses": [{"resources": {"limits": {"cpu": "1"}}}]}
    assert study.millicores(pod) == 1000


def test_seeded_and_the_top_up_beside_kubernetes(monkeypatch, tmp_path):
    made = {}
    monkeypatch.setattr(scaler, "DayZeroController", type("C", (), {
        "_http_get": None, "watch": "watch", "tick": "tick", "__init__": lambda s, policy, **kw: made.update(p=policy, c=s), "run": lambda s: None}))
    (tmp_path / "peak.json").write_text(json.dumps(study.peak_rates()))
    a = type("A", (), {"max_pods": 8, "target": 2.0, "metrics_url": "", "namespace": "n", "front_door": "r_", "peak_rates": tmp_path / "peak.json"})
    costs, least = json.loads(study.COSTS.read_text()), {}
    for s, c in costs.items():
        scaler.cost_based("seeded", s, c, a, None, None, None)
        assert made["c"].tick == "tick" and made["p"].relief and made["p"].top_up
        least[s] = made["p"].decide(0, dict.fromkeys(c["cpu_seconds"], 0.0), 1)["pods"]
        scaler.cost_based("seeded_alone", s, c, a, None, None, None)
        assert made["c"].tick == "tick" and made["p"].relief and made["p"].top_up is None
        scaler.cost_based("top_up_only", s, c, a, None, None, None)
        assert made["c"].tick == "watch" and made["p"].top_up
    assert least == {o["metadata"]["name"]: o["spec"]["minReplicaCount"] for o in study.scalers("hpa_rate_topup", costs)}


def test_on_time_is_told_what_its_name_says(monkeypatch, tmp_path):
    made = {}
    monkeypatch.setattr(scaler, "DayZeroController", type("C", (), {"_http_get": None, "__init__": lambda s, policy, **kw: made.update(p=policy), "run": lambda s: None}))
    (tmp_path / "peak.json").write_text(json.dumps(study.peak_rates()))
    a = type("A", (), {"max_pods": 8, "target": 1.4, "metrics_url": "", "namespace": "n", "front_door": "r_", "peak_rates": tmp_path / "peak.json"})
    costs, told = {**json.loads(study.COSTS.read_text())["storefront"], "accept": {"r_x": 5.0}}, {}
    for arm in study.ON_TIME:
        scaler.cost_based(arm, "storefront", costs, a, None, None, None)
        told[arm] = sum(made["p"].plan.peak_rates.values())
        assert made["p"].top_up is None and made["p"].learner and made["p"].relief
        assert (made["p"].waits.room == 0) == (arm == "on_time_now")
        assert made["p"].waits.busy_cost == 1.4 and made["p"].waits.accept == {"r_x": 5.0}
    assert told["on_time_half"] == told["on_time"] / 2 and told["on_time_double"] == 2 * told["on_time"] and told["on_time_blind"] != told["on_time"]
    assert study.NEEDS_PEAK == scaler.NEEDS_PEAK


def test_slowdown_is_measured_against_the_costs_file_and_never_falls():
    import capacity
    costs = {"storefront": {"cpu_seconds": {"r_a": 0.02}, "pod_cores": 0.5}, "photos": {"cpu_seconds": {"r_b": 0.1}, "pod_cores": 0.5}}

    def row(users, pods, cpu, requests):
        return {"step": f"shop-{users}", "users": users, "pods": {"storefront": pods, "photos": 1}, "cpu": {"storefront": cpu, "photos": 0.1},
                "seconds": {"storefront": 100, "photos": 100}, "idle": {"storefront": 0.01, "photos": 0}, "answered": {"r_a": requests, "r_b": 1}}
    rows = [row(600, 3, 135, 6000), row(150, 1, 31, 1500), row(300, 2, 80, 3000)]      # 132/120, 30/30 and 78/60, without the idle use
    assert capacity.cpu_factor(rows, "storefront", costs) == [[1, 1.0], [2, 1.3], [3, 1.3]]
    assert capacity.cpu_factor(rows, "photos", costs) == [[1, 1.0]]              # one photo says nothing


def test_capacity_steps_fit_the_machine():
    import capacity
    costs = json.loads(study.COSTS.read_text())
    for _, users, front, burned, size in capacity.STEPS:
        pods = capacity.pods_for(costs, users) | ({"storefront": front} if front else {})
        assert sum(n * costs[s]["pod_cores"] for s, n in pods.items()) * 0.8 + burned + (size - 1) * 0.5 <= 10


def test_a_kubernetes_autoscaler_that_stops_in_the_middle_is_seen(tmp_path):
    (tmp_path / "start.txt").write_text("1000")
    rows = [(1000 + t, 12 if t < 100 or t > 400 else 11) for t in range(-50, 620, 5)]
    (tmp_path / "hpa.csv").write_text("time,working\n" + "".join(f"{t},{n}\n" for t, n in rows))
    assert study.hpa_silence(tmp_path) == 310
    item = lambda ok: {"status": {"conditions": [{"type": "ScalingActive", "status": ok}]}}       # noqa: E731
    assert study.working([item("True"), item("False"), {"status": {}}]) == 1
    (tmp_path / "hpa.json").write_text(json.dumps({"items": [item("True")] * 12}))
    assert "310 s" in study.broken(tmp_path, "hpa_rate")


def test_no_sign_in_for_five_seconds_is_not_poor_service(tmp_path):
    count = lambda n: {"values": {"count": n}}          # noqa: E731
    (tmp_path / "pattern.json").write_text(json.dumps({"knots": [[0, 600], [600, 600]]}))
    (tmp_path / "k6-summary.json").write_text(json.dumps({"metrics": {
        **{f"sent{{bin:{b},kind:light}}": count(100) for b in range(120)}, "sent{bin:3,kind:login}": count(4), "poor{bin:3,kind:login}": count(2)}}))
    assert study.poor_seconds(tmp_path) == study.poor_seconds(tmp_path, ["login"]) == [b == 3 for b in range(120)]
