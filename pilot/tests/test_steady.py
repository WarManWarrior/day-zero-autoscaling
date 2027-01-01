"""The CPU fix, cost learning and memory (docs/CPU_FIX.md)."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "controllers"))
from day_zero import CostLearner, Crowd, Guesses, DayZeroPolicy, FullPods, LaunchPlan, Misses, TopUp, ReplicaLimits, RouteCosts, megabytes, parse_answered

COSTS = RouteCosts({"a": 0.01, "b": 0.05}, pod_cores=0.5, startup_seconds=10)


def feed(policy, rates, pods=1, start=0.0):
    out = []
    for i, r in enumerate(rates):
        pods = policy.decide(start + 5 * i, r if isinstance(r, dict) else {"a": r}, pods)["pods"]
        out.append(pods)
    return out


def test_steady_rise_is_seen_over_two_readings_and_damped():
    policy = DayZeroPolicy.steady(COSTS)
    for i, r in enumerate((100, 100, 200, 200)):
        d = policy.decide(5 * i, {"a": r}, 4)
    # 1 core more in 10 s, over 15 s ahead that fade with 20 s: 20 x (1 - e^-0.75) = 10.55
    assert d["expected_cores"] - d["demand_cores"] == pytest.approx(0.1 * 10.553, rel=1e-3)


def test_pods_only_the_forecast_wanted_go_soon_and_others_stay_for_three_startups():
    policy = DayZeroPolicy.steady(COSTS)
    pods = feed(policy, [100, 100, 200, 200] + [200] * 12)
    assert max(pods) > 5 and pods[-1] == 5             # 2 cores / (0.5 x 0.85) = 4.7
    after = feed(policy, [20] * 9, pods[-1], start=80)
    assert after[:4] == [5] * 4 and after[-1] == 1     # last wanted at 75 s, kept for 30 s


def test_without_forecast_it_never_asks_for_more_than_demand():
    policy = DayZeroPolicy.steady(COSTS, forecast=False)
    assert max(feed(policy, [100, 200, 300, 300])) == 8


def test_scarcer_resource_decides():
    heavy = RouteCosts({"a": 0.01}, 0.5, 10, memory_mb_seconds={"a": 20.0}, pod_memory_mb=200)
    p = DayZeroPolicy.steady(heavy)
    d = p.decide(0, {"a": 50}, 1)                       # CPU: 1.2 pods. Memory: 1,000 MB / (200 x 0.75) = 6.7
    assert d["pods"] == 7 and d["memory_pods"] == pytest.approx(6.667, rel=1e-3)
    assert DayZeroPolicy.steady(COSTS).decide(0, {"a": 50}, 1)["pods"] == 2


def test_memory_comes_from_the_costs_file(tmp_path):
    raw = {"cpu_seconds": {"a": 0.01}, "pod_cores": 0.5, "startup_seconds": 10}
    path = tmp_path / "c.json"
    path.write_text(json.dumps(raw))
    assert RouteCosts.load(path).pod_memory_mb is None
    path.write_text(json.dumps({**raw, "memory": {"limit_mb": 256, "idle_mb": 56, "mb_seconds": {"a": 3}}}))
    assert RouteCosts.load(path).pod_memory_mb == 200
    path.write_text(json.dumps({**raw, "memory": {"limit_mb": 50, "idle_mb": 56, "mb_seconds": {"a": 3}}}))
    with pytest.raises(ValueError):
        RouteCosts.load(path)
    assert [megabytes(x) for x in ("2048Ki", "64Mi", "1Gi", "1048576")] == [2, 64, 1024, 1]


def test_learner_finds_which_route_costs_more_than_measured():
    rng, learner, true = random.Random(1), CostLearner(), {"a": 0.006, "b": 0.08}
    for _ in range(60):
        rates = {"a": rng.uniform(20, 200), "b": rng.uniform(2, 30)}
        used = sum(rates[r] * c for r, c in true.items()) * rng.gauss(1, 0.03)
        learner.learn(rates, used, 20, COSTS)
    learnt = learner.apply(COSTS).cpu_seconds
    assert learnt["a"] == pytest.approx(0.006, rel=0.1) and learnt["b"] == pytest.approx(0.08, rel=0.1)


def test_learner_ignores_what_full_pods_cannot_show_and_forgets_on_release():
    learner = CostLearner()
    learner.learn({"a": 100}, 0.5, 1, COSTS)            # one full pod, twice the work it can do
    assert not learner.times
    learner.learn({"a": 10}, 0.2, 1, COSTS)
    assert 1 < learner.times["a"] <= 2
    learner.forget()
    assert not learner.times


def test_learner_waits_for_settled_pods_and_new_readings():
    learner, two = CostLearner(), frozenset({"x", "y"})
    for i in range(20):
        t = 5.0 * i
        pods = two if t < 30 else frozenset({"x", "z"})
        learner.observe(t, pods, (str(t // 15), {p: 0.2 for p in pods}), {"a": 20 * t}, COSTS)
        if t < 80:                                      # pods changed at 30 s; settled at 50 s; a window ends at 80 s
            assert not learner.times
    assert learner.times["a"] > 1.5                     # 0.4 cores used where 0.2 were expected


def test_policy_scales_on_learned_costs():
    policy = DayZeroPolicy.steady(COSTS, learner=CostLearner(), limits=ReplicaLimits())
    policy.learner.learn({"a": 50}, 1.0, 4, COSTS)
    assert policy.decide(0, {"a": 100}, 1)["demand_cores"] > 1.8


def test_redirects_count_as_answers():
    line = 'haproxy_backend_http_responses_total{proxy="r_a",code="%s"} %d\n'
    assert parse_answered("".join(line % x for x in (("2xx", 3), ("3xx", 4), ("5xx", 9)))) == {"r_a": 7}


def test_full_pods_get_help_even_when_the_count_falls():
    """Users who wait ask for less: the count says one pod is enough, or one too many, while the pods are at their limit."""
    relief = FullPods()
    pods, full = frozenset({"a", "b"}), {"a": 0.5, "b": 0.49}
    assert not relief.observe(0, pods, 2, ("t0", full), 0.5)               # just became ready
    assert not relief.observe(10, pods, 2, ("t1", full), 0.5)              # this reading covers their start
    assert relief.observe(20, pods, 2, ("t2", full), 0.5)
    assert not relief.observe(25, pods, 2, ("t2", full), 0.5)              # the same reading
    assert not relief.observe(35, pods, 2, ("t3", {"a": 0.5, "b": 0.3}), 0.5)
    assert not relief.observe(50, pods, 3, ("t4", full), 0.5)              # help is on its way

    costs = RouteCosts({"r": 0.01}, pod_cores=0.5, startup_seconds=8)
    policy = DayZeroPolicy.steady(costs, relief=relief)
    assert policy.decide(0, {"r": 20}, 1)["pods"] == 1
    assert policy.decide(5, {"r": 20}, 1, drowning=True)["pods"] == 2
    assert policy.decide(20, {"r": 20}, 2)["pods"] == 2                    # kept for three start-ups
    assert policy.decide(40, {"r": 20}, 2)["pods"] == 1
    policy.limits.n_max = 2
    assert policy.decide(45, {"r": 20}, 2, drowning=True)["pods"] == 2     # never above the most allowed


def test_relief_has_no_effect_until_asked_for():
    costs = RouteCosts({"r": 0.01}, pod_cores=0.5, startup_seconds=8)
    assert DayZeroPolicy.steady(costs).relief is None
    assert "drowning" not in DayZeroPolicy.steady(costs).decide(0, {"r": 20}, 1)


def test_plan_keeps_more_pods_where_they_start_slowly_and_one_where_one_is_enough():
    plan, busy, idle = LaunchPlan({"a": 100}), RouteCosts({"a": 0.01}, 0.2, 10), {"a": 0}             # 5 full pods at the busiest moment
    assert plan.pods(idle, 15, busy, 12) == pytest.approx(1.5)                                        # 30% of them
    assert plan.pods({"a": 60}, 10, busy, 12) == pytest.approx(3.0 + 0.05 * 5)
    assert plan.pods({"a": 60}, 45, busy, 12) == pytest.approx(3.0 + 0.225 * 5)
    assert plan.pods({"a": 90}, 45, busy, 12) == pytest.approx(5.0)                                   # never for more users than planned
    assert plan.pods({"a": 200}, 45, busy, 12) == pytest.approx(10.0)                                 # but it follows real load
    assert plan.pods(idle, 45, RouteCosts({"a": 0.001}, 0.2, 40), 12) < 1


def test_planned_is_ready_before_the_first_user():
    policy = DayZeroPolicy.planned(RouteCosts({"a": 0.01}, 0.2, 10), {"a": 100})
    assert policy.decide(0, {"a": 0}, 1)["pods"] == 2 and policy.decide(5, {"a": 0}, 2)["pods"] == 2


def test_a_rare_kind_is_judged_by_the_crowd_and_a_common_one_by_its_own_count():
    crowd = Crowd({"common": 200.0, "rare": 0.2})
    for _ in range(3):
        rates, growth = crowd.read(5, {"common": 200, "rare": 0.2}, 15)
    assert growth == 1 and rates["rare"] == pytest.approx(0.2)
    rates, _ = crowd.read(5, {"common": 200, "rare": 1.0}, 15)           # five instead of one
    assert rates["rare"] < 0.35 and rates["common"] == pytest.approx(200, rel=0.01)
    for _ in range(24):
        rates, _ = crowd.read(5, {"common": 200, "rare": 1.0}, 15)       # but it isn't chance if it lasts
    assert rates["rare"] > 0.7


def test_look_ahead_follows_the_crowd_fades_and_stops_at_what_was_expected():
    crowd = Crowd({"a": 400.0})
    crowd.read(5, {"a": 100}, 15)
    assert crowd.read(5, {"a": 150}, 15)[1] == pytest.approx((150 + 10 * 10 * (1 - 0.22313)) / 150, rel=1e-3)
    assert crowd.read(5, {"a": 390}, 15)[1] == pytest.approx(400 / 390)
    assert crowd.read(5, {"a": 100}, 15)[1] == 1.0 and crowd.read(5, {"a": 0}, 15)[1] == 1.0


def test_top_up_gives_cpu_at_once_within_limits_and_takes_it_back_later():
    costs, top_up = RouteCosts({"a": 0.01}, 0.5, 15, top_up=3.0), TopUp()
    assert top_up.size(0, 0.4, 0, 1, costs) == 1                          # enough as it is
    assert top_up.size(1, 0.63, 0, 1, costs) == pytest.approx(1.3)        # in steps of a tenth, upwards
    assert top_up.size(2, 0.4, 0.4, 1, costs) == pytest.approx(1.3)       # unanswered work counts too, and nothing is given back yet
    assert top_up.size(3, 5.0, 0, 1, costs) == 2                          # never more than twice
    assert top_up.size(4, 5.0, 0, 12, costs) == 2 and top_up.size(9, 0.4, 0, 1, costs) == 1
    assert TopUp().size(0, 5.0, 0, 1, RouteCosts({"a": 0.01}, 1.0, 15)) == 1      # a pod that can't use more never gets more


def test_elastic_learns_when_more_users_come_than_expected():
    policy = DayZeroPolicy.elastic(RouteCosts({"a": 0.01}, 0.2, 10), {"a": 100})
    assert policy.decide(0, {"a": 0}, 1)["pods"] == 2                     # half of 80% of 1 core, in pods of 0.2
    for t in range(5, 40, 5):
        policy.decide(t, {"a": 200}, 10)
    assert policy.plan.peak_rates["a"] == pytest.approx(220) and policy.crowd.peak_rates == policy.plan.peak_rates
    policy.decide(40, {"a": 20}, 10)
    assert policy.plan.peak_rates["a"] == pytest.approx(220)
    plain = DayZeroPolicy.planned(RouteCosts({"a": 0.01}, 0.2, 10), {"a": 100})
    plain.decide(0, {"a": 200}, 1)
    assert plain.plan.peak_rates["a"] == 100 and plain.cpu_now(0, {"a": 200}, {}, 1) == 1


def test_a_clump_of_rare_requests_gets_cpu_but_no_pod():
    costs = RouteCosts({"common": 1e-6, "rare": 1.5}, 0.5, 15, top_up=2.0)
    policy = DayZeroPolicy.elastic(costs, {"common": 200.0, "rare": 0.2})
    policy.decide(0, {"common": 200, "rare": 0.2}, 1)
    clump = {"common": 200.0, "rare": 0.6}
    assert policy.decide(5, clump, 1)["pods"] == 1 and policy.cpu_now(5, clump, {"rare": 1}, 1) == 2


def test_before_any_traffic_the_room_comes_from_the_start_up_time():
    pods = {}
    for boot in (15, 75):
        policy = DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, boot), {"a": 100}, top_up=False, trust=1.0)      # ten pods at the busiest moment
        pods[boot] = policy.decide(0, {"a": 0}, 1)["pods"]
    assert pods == {15: 3, 75: 6}               # 3.5 x 8% of ten pods, and twice as much for a start-up four times as long
    assert policy.top_up is None and policy.relief is None


def test_the_room_is_learned_from_the_forecasts_own_misses():
    def room(crowds):
        misses = Misses()
        return [misses.room(5.0 * i, 5.0, c, c, 100.0, 20.0) for i, c in enumerate(crowds)]

    calm, wild = room([50] * 60), room([20, 20, 20, 20, 90, 90, 90, 90] * 8)
    assert calm[0] == pytest.approx(0.28) and calm[-1] < 0.05
    assert wild[-1] > 0.6
    assert room([0] * 60)[-1] == pytest.approx(0.28)            # nobody came yet: nothing learned


def test_with_the_top_up_never_fewer_pods_than_at_launch():
    policy = DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, 55, top_up=2.0), {"a": 100})
    pods = [policy.decide(5.0 * i, {"a": 5}, 3)["pods"] for i in range(60)]
    assert pods[-1] == policy.decide(300, {"a": 0}, 3)["pods"] == 3 and min(pods) == 3 and policy.top_up is not None
    plain = DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, 15), {"a": 100}, top_up=False)
    assert [plain.decide(5.0 * i, {"a": 5}, 3)["pods"] for i in range(60)][-1] < 3


SLOWING = ((1, 1.0), (4, 1.0), (8, 1.5), (12, 2.0))


def test_costs_are_priced_as_at_the_busiest_moment():
    costs = RouteCosts({"a": 0.01}, 0.1, 15, cpu_factor=SLOWING)
    ours = costs.at_busiest({"a": 50}, 12)      # five pods if each did as much as one alone
    most = costs.pods_for(0.5, 1.0, 12)
    assert 6 < most < 8 and ours.factor(1) == ours.factor(most) == pytest.approx(costs.factor(most))
    assert ours.factor(12) == 2.0 and all(ours.factor(n) >= costs.factor(n) - 1e-9 for n in range(1, 13))
    assert RouteCosts({"a": 0.01}, 0.1, 15).at_busiest({"a": 60}, 12).factor(5) == 1.0


def test_a_new_version_is_priced_at_its_own_busiest_moment():
    policy = DayZeroPolicy.seeded(RouteCosts({"a": 0.005}, 0.1, 15, cpu_factor=SLOWING), {"a": 80}, limits=ReplicaLimits(n_max=12))
    assert policy.costs.factor(1) == 1.0            # four pods are enough
    policy.use(RouteCosts({"a": 0.01}, 0.1, 15, cpu_factor=SLOWING))
    assert policy.costs.factor(1) > 1.4
    policy.use(RouteCosts({"a": 0.005, "new": 0.1}, 0.1, 15))       # a kind of request nobody expected
    assert policy.costs.factor(1) == 1.0


def test_plans_for_fewer_than_expected_and_grows_when_more_come():
    policy = DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, 15), {"a": 100})
    assert sum(policy.plan.peak_rates.values()) == pytest.approx(80)
    for i in range(6):
        policy.decide(5.0 * i, {"a": 120}, 8)
    assert sum(policy.plan.peak_rates.values()) == pytest.approx(132)


def test_with_a_top_up_only_a_pod_at_its_largest_size_is_full():
    def full(use):
        relief, policy = FullPods(), DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, 15, top_up=1.5), {"a": 100})
        pods = frozenset({"p"})
        relief.observe(0, pods, 1, ("t0", {"p": 0.0}), policy.most_cores)
        return relief.observe(20, pods, 1, ("t1", {"p": use}), policy.most_cores)
    assert not full(0.1) and full(0.15)


def test_guesses_trust_what_missed_least():
    def last(crowds):
        guesses, before = Guesses(), crowds[0]
        for c in crowds:
            soon, before = guesses.soon(5.0, c, (c - before) / 5.0, 20.0, 100.0), c
        return guesses, soon
    steady, soon = last([60.0] * 40)
    assert soon == pytest.approx(60, abs=1)
    swinging, soon = last([20.0, 20, 20, 20, 90, 90, 90, 90] * 8)
    weight = [-m for m in swinging._missed]
    assert weight.index(max(weight)) >= 3 and 40 < soon < 75            # back towards the last minute's average, not on along the trend
    assert last([0.0] * 5)[1] == 0


def test_a_crowd_expected_to_shrink_needs_fewer_pods_only_with_a_top_up():
    def pods(top_up, lean=True):
        policy = DayZeroPolicy.seeded(RouteCosts({"a": 0.01}, 0.1, 15, top_up=2.0), {"a": 100}, top_up=top_up, lean=lean)
        policy.limits.hold_seconds = 0
        return [policy.decide(5.0 * i, {"a": r}, 1)["pods"] for i, r in enumerate([5, 5, 5, 5, 78] * 12)][-1]
    assert pods(True) < pods(True, lean=False) and pods(False) == pods(False, lean=False)


def test_waiting_work_is_cleared_in_a_share_of_what_users_accept():
    costs = RouteCosts({"a": 0.01}, 0.5, 15, top_up=2.0)
    slow = RouteCosts({"a": 0.4}, 0.5, 15, top_up=2.0)
    assert costs.patience == 1 and slow.patience == pytest.approx(2.0)
    assert TopUp().size(0, 0.5, 0.25, 1, costs) == pytest.approx(1.3)           # in 2 s
    assert TopUp(hurry=0.5).size(0, 0.5, 0.25, 1, costs) == pytest.approx(2.0)  # in half a second
    assert TopUp(hurry=0.5).size(0, 0.5, 0.25, 1, slow) == pytest.approx(1.5)   # in one: its users accept two


def test_learning_as_a_whole_ignores_noise_but_not_a_wrong_cost():
    def learned(true, **how):
        rng, learner, costs = random.Random(3), CostLearner(**how), RouteCosts({"a": 0.01, "b": 0.02}, 1.0, 15)
        for _ in range(60):
            rates = {"a": rng.uniform(10, 60), "b": rng.uniform(5, 30)}
            learner.learn(rates, sum(rates[r] * c for r, c in true.items()) * rng.gauss(1, 0.1), 3, costs)
        return learner.apply(costs).demand({"a": 35, "b": 17})
    right, usual = {"a": 0.01, "b": 0.02}, 0.69
    assert usual - 0.02 < learned(right, whole=True) < learned(right, low=1.0)
    assert learned({"a": 0.005, "b": 0.01}, whole=True) == pytest.approx(usual, rel=0.05)        # never less than measured, all together
    assert learned({"a": 0.01, "b": 0.04}, whole=True) == pytest.approx(1.03, rel=0.08)
    fresh = CostLearner(whole=True)
    fresh.learn({"a": 50}, 0.9, 3, RouteCosts({"a": 0.01}, 1.0, 15))
    fresh.forget()
    assert fresh.apply(RouteCosts({"a": 0.01}, 1.0, 15)).cpu_seconds == {"a": 0.01}


def test_a_late_reading_does_not_inflate_the_last_minutes_average():
    soon = {}
    for last in (5.0, 15.0):
        guesses = Guesses()
        for _ in range(40):
            guesses.soon(5.0, 100.0, 0.0, 20.0, 200.0)
        soon[last] = guesses.soon(last, 100.0, 0.0, 20.0, 200.0)
    assert soon[5.0] == pytest.approx(100) and soon[15.0] == pytest.approx(100, rel=0.05)


def test_requests_being_worked_on_as_usual_are_no_queue():
    policy = DayZeroPolicy.seeded(RouteCosts({"heavy": 1.0}, 0.5, 15, top_up=2.0), {"heavy": 0.4})
    policy.decide(0, {"heavy": 0.2}, 1)
    assert policy.cpu_now(0, {"heavy": 0.2}, {"heavy": 0.4}, 1) == 1          # each takes 2 s, so 0.4 are always there
    assert policy.cpu_now(1, {"heavy": 0.2}, {"heavy": 3}, 1) == 2


def test_silence_after_traffic_is_no_error_with_the_forecast_on():
    policy = DayZeroPolicy.steady(COSTS, limits=ReplicaLimits())
    route = next(iter(COSTS.cpu_seconds))
    for i, n in enumerate((0, 0, 100, 0)):
        assert policy.decide(5.0 * i, {route: n}, 1)["pods"] >= 1
