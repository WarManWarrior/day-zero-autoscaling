"""The tuning trials: order, rule and stopping. No cluster needed."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "study")]
import tune  # noqa: E402


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(tune, "TRIALS", tmp_path)
    monkeypatch.setattr(tune, "STOP", tmp_path / "STOP")
    monkeypatch.setattr(tune.time, "sleep", lambda s: None)
    monkeypatch.setattr(tune.study, "score", lambda out: (10, 3500))
    return tmp_path


def found(arm, by_value):
    return {(arm, v): {p: r for p in tune.PATTERNS} for v, r in by_value.items()}


def test_every_autoscaler_gets_as_many_runs():
    jobs = tune.first_jobs()
    assert len(jobs) == len(set(jobs)) == 32 and jobs == tune.first_jobs()
    assert {sum(j[0] == a for j in jobs) for a in tune.GRID} == {6}
    assert {j[2] for j in jobs[:16]} == {6}                                 # a whole pattern first


def test_choice():
    pick = lambda by: tune.choose(found("hpa_cpu", by), "hpa_cpu")          # noqa: E731
    assert pick({0.6: (10, 0, 1.34), 0.7: (15, 0, 1.2), 0.8: (40, 0, 1.0)}) == 0.7      # within 5 s: less CPU
    assert pick({0.6: (0, 0, 1.36), 0.7: (30, 0, 1.2), 0.8: (40, 0, 1.0)}) == 0.7       # too much CPU
    assert pick({0.6: (0, 0, 1.6), 0.7: (0, 0, 1.5), 0.8: (9, 0, 1.4)}) == 0.8          # none fits: least CPU
    assert pick({0.6: (0, 0, 1.6), 0.7: (0, 0, 1.5)}) is None


def test_one_step_further_from_the_edge():
    edge = found("hpa_cpu", {0.6: (0, 0, 1.2), 0.7: (30, 0, 1.1), 0.8: (40, 0, 1.0)})
    assert tune.beyond(edge, "hpa_cpu") == 0.5
    assert tune.beyond(found("steady", {0.75: (0, 0, 1.6), 0.85: (0, 0, 1.5), 0.95: (0, 0, 1.4)}), "steady") is None
    assert tune.beyond(found("hpa_cpu", {0.6: (0, 0, 1.6), 0.7: (0, 0, 1.2), 0.8: (30, 0, 1)}), "hpa_cpu") is None


def test_ideal_is_the_least_that_carries_the_users():
    costs = json.loads(tune.study.COSTS.read_text())
    rest = tune.ideal(costs, [[0, 0], [599, 0], [600, 1]])
    assert rest == pytest.approx(600 * sum(c["pod_cores"] for c in costs.values()), rel=0.01)
    assert tune.ideal(costs, [[0, 1], [600, 1]]) > rest


def test_stop_finishes_the_run_and_goes_on_later(place, monkeypatch):
    ran = []

    def one_run(out, arm, pattern, setting):
        out.mkdir()
        ran.append(out.name)
        if len(ran) == 2:
            tune.STOP.touch()                                               # asked while the second run is going

    monkeypatch.setattr(tune.study, "one_run", one_run)
    jobs = tune.first_jobs()
    assert [tune.do(j, math.inf) for j in jobs[:4]] == [True, True, False, False]
    tune.folder(jobs[2]).mkdir()                                            # a run cut short by a power cut
    tune.STOP.unlink()
    assert all(tune.do(j, math.inf) for j in jobs[:4])
    assert ran == [tune.folder(j).name for j in jobs[:4]]
    assert not tune.do(jobs[5], tune.time.time() + 60)                      # no time left


def test_two_failures_settle_a_run(place, monkeypatch):
    def fails(out, *a):
        out.mkdir()
        (out / "INVALID").write_text("no")
    monkeypatch.setattr(tune.study, "one_run", fails)
    clock = iter(range(1000, 9999))
    monkeypatch.setattr(tune.time, "time", lambda: next(clock))
    assert tune.do(tune.first_jobs()[0], math.inf)
    assert len(list((place / "discarded").iterdir())) == 2


def test_added_runs_mirror_the_first_plan():
    jobs = tune.added_jobs()
    assert len(jobs) == len(set(jobs)) == 12 and not set(jobs) & set(tune.first_jobs())
    assert {j[1] for j in jobs} == set(tune.GRID["steady"]) and {j[2] for j in jobs} == set(tune.PATTERNS)
    assert tune.choose(found("relief", {0.75: (5, 0, 1.3), 0.85: (30, 0, 1.2)}), "relief") is None


def test_plan_runs_come_twice_and_stop_safely(place, monkeypatch):
    monkeypatch.setattr(tune, "PLAN_ROUNDS", [place / "a", place / "b"])
    monkeypatch.setattr(tune.study, "SLOWDOWN", tune.study.COSTS)     # any file that is there: the plan refuses to start without it
    monkeypatch.setattr(tune.study, "sh", lambda *a, **k: None)
    monkeypatch.setattr(tune.study, "say", print, raising=False)
    ran = []

    def one_run(out, arm, pattern, setting):
        out.mkdir()
        (out / "costs.json").write_text(tune.study.COSTS.read_text())
        (out / "pattern.json").write_text((tune.study.HERE / f"patterns/launch-{pattern}.json").read_text())
        ran.append((out.parent.name, arm, setting, pattern))
        if len(ran) == 4:
            tune.STOP.touch()

    monkeypatch.setattr(tune.study, "one_run", one_run)
    assert not tune.run_plan(math.inf) and len(ran) == 4
    tune.STOP.unlink()                                                      # what starting again does
    assert tune.run_plan(math.inf) and len(ran) == len(set(ran)) == 12
    assert [r[0] for r in ran] == ["a"] * 6 + ["b"] * 6


def test_scores_can_read_the_repeats(place, tmp_path):
    other = tmp_path / "again/ours-0.75-pattern-6"
    other.mkdir(parents=True)
    (other / "done").write_text(json.dumps(["ours", 0.75, 6]))
    (other / "costs.json").write_text(tune.study.COSTS.read_text())
    (other / "pattern.json").write_text((tune.study.HERE / "patterns/launch-6.json").read_text())
    assert tune.scores() == {} and list(tune.scores(tmp_path / "again")) == [("ours", 0.75)]


def test_practice_after_the_change_has_its_own_patterns():
    jobs = [tune.again_jobs(n) for n in (0, 1)]
    assert jobs == [tune.again_jobs(n) for n in (0, 1)] and jobs[0] != jobs[1]
    for round_ in jobs:
        assert sorted(round_) == sorted((a, v[0], p) for a, v in tune.AGAIN.items() for p in (16, 17))
    apps = [json.loads((tune.HERE / f"patterns/launch-{p}.json").read_text())["app"] for p in range(11, 18)]
    assert len(set(apps)) == 7                          # none of the judged ones


def test_runs_beside_prophet_are_new_patterns_in_a_fixed_order():
    jobs = [tune.beside_jobs(n) for n in (0, 1)]
    assert jobs == [tune.beside_jobs(n) for n in (0, 1)] and jobs[0] != jobs[1]
    for round_ in jobs:
        assert sorted(round_) == sorted((a, v[0], p) for a, v in tune.BESIDE.items() for p in (8, 9))
    for p in (8, 9):
        knots = json.loads((tune.HERE / f"patterns/launch-{p}.json").read_text())["knots"]
        assert knots[-1][0] == 600 and max(r for _, r in knots) == 600


def test_mark_of_the_practice_after_the_change():
    def mark(ours, prophet, rate):
        return tune.again_mark([{("seeded", 2.5): {16: ours, 17: ours}, ("prophet", 0.5): {16: prophet, 17: prophet}, ("hpa_rate", 0.85): {16: rate, 17: rate}}] * 2)
    assert mark((5, 3300), (40, 3400), (36, 3000)) == "MARK MET"
    assert mark((5, 3301), (40, 3400), (36, 3000)) == "MARK MISSED on CPU alone"
    assert mark((26, 3000), (40, 3400), (36, 3000)) == "MARK MISSED"            # 10 s less, but not 30%
    assert mark((0, 3000), (40, 3400), (14, 3000)) == "MARK MISSED"             # too easy to tell


def test_practice_without_the_boost_chooses_fair_settings():
    assert sorted(tune.on_time_jobs(0)) == sorted((a, v, p) for a, values in tune.ON_TIME.items() for v in values for p in (16, 17))
    assert set(tune.ON_TIME) <= {"on_time", "hpa_rate", "hpa_cpu", "prophet"}

    def choice(**ours):
        found = {("on_time", 1.0): (12, 3900), ("on_time", 1.2): (8, 4200), ("hpa_rate", 0.5): (20, 4500), ("hpa_rate", 0.65): (30, 4100), ("hpa_cpu", 0.4): (25, 4300),
                 ("prophet", 0.4): (40, 5000), **{("on_time", float(k[1:]) / 10): v for k, v in ours.items()}}
        earlier = {("hpa_rate", 0.85): (60, 3700), ("prophet", 0.5): (65, 4100), ("seeded", 2.5): (5, 3800)}
        return tune.on_time_choice(*({k: {16: (*v, 1), 17: (*v, 1)} for k, v in d.items()} for d in (found,)), [{k: {16: (*v, 1), 17: (*v, 1)} for k, v in earlier.items()}] * 2)
    assert choice() == "GO ON with on_time at 1.2 against {'hpa_rate': 0.65, 'hpa_cpu': 0.4, 'prophet': 0.5}"
    assert "at 1.0 against" in choice(_12=(16, 4200))           # 9 s less than Kubernetes by CPU isn't enough
    assert choice(_12=(16, 4200), _10=(16, 3900)).startswith("DON'T")
    assert choice(_12=(8, 4800), _10=(40, 3900)).startswith("DON'T")


def test_no_means_while_a_run_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(tune, "run", lambda until, jobs: True)
    with pytest.raises(SystemExit, match="NO MEANS"):
        tune.run_plan(0, [tmp_path / "a", tmp_path / "b"], tune.again_jobs)


def test_a_job_that_failed_twice_gets_another_chance_after_a_restart(monkeypatch, tmp_path):
    tries = []
    monkeypatch.setattr(tune, "TRIALS", tmp_path)
    monkeypatch.setattr(tune.time, "sleep", lambda s: None)
    monkeypatch.setattr(tune.study, "one_run", lambda out, *how: (out.mkdir(), tries.append(out), json.loads("")))         # as when kubectl answers nothing
    clock = iter(range(1, 99))
    monkeypatch.setattr(tune.time, "time", lambda: next(clock))
    for n in (2, 4):
        assert tune.do(("seeded", 2.5, 16), 1e12) and len(tries) == n
    assert not (tune.folder(("seeded", 2.5, 16)) / "done").exists()
