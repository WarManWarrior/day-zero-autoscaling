"""The judged runs: traffic rule, order, stopping and verdict. No cluster needed."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "study")]
import judged  # noqa: E402


def day(**calls):
    return [("me" + a[0], a, [n.get(m, 0) for m in range(1440)]) for a, n in calls.items()]


def test_traffic_rule():
    steady = {m: 5 for m in range(100, 110)}
    first = day(old=steady)
    second = day(old={m: 99 for m in range(10)}, new=steady, nearly_new={m: 4 for m in range(200, 210)}, burst={7: 1000}, late={m: 9 for m in range(1435, 1440)})
    found = judged.launches([first, second])
    assert found == [("new", 1540, [5] * 10)]           # not: there before, the same owner's smaller app, a single burst, cut off by the end
    k = judged.traces.knots([1, 2] + [0] * 8, 600, 60)
    assert k[0] == [0, 0] and k[-1] == [600, 0] and [90, 600] in k and [30, 300] in k


def test_order_is_fixed_and_every_round_is_complete():
    rounds = [judged.jobs(n) for n in range(3)]
    assert rounds == [judged.jobs(n) for n in range(3)] and rounds[0] != rounds[1] != rounds[2]
    assert all(len(r) == len(set(r)) == 30 for r in rounds)


def data(**poor):
    base = {"seeded": 10, "hpa_rate": 40, "hpa_cpu": 60, "prophet": 45, "seeded_alone": 30, "hpa_rate_topup": 12}
    cpu = {"seeded": 3300}
    return {a: {p: [(poor.get(a, [v] * 5)[i], poor.get("cpu", cpu).get(a, 3000))] * 3 for i, p in enumerate(judged.PATTERNS)} for a, v in base.items()}


@pytest.mark.parametrize("changes, met", [
    ({}, True),                                         # 75% less, 30 s, exactly 10% more CPU
    ({"cpu": {"seeded": 3303}}, False),
    ({"seeded": [30] * 5}, False),                      # only 25% less
    ({"seeded": [0, 0, 0, 0, 40]}, False),              # a tie that isn't zero
    ({"seeded": [0] * 5, "hpa_rate": [60, 60, 60, 0, 0]}, True),
    ({"seeded": [0] * 5, "hpa_rate": [80, 80, 0, 0, 0]}, False)])
def test_verdict(changes, met):
    _, best, found = judged.decide(data(**changes))
    assert best == "hpa_rate" and found[best]["met"] == met
    assert changes.get("seeded", [1])[0] == 0 or not found["hpa_rate_topup"]["met"]


def test_runs_stop_and_go_on_and_no_verdict_before_the_end(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(judged, "ROUNDS", [tmp_path / f"r{n}" for n in range(3)])
    monkeypatch.setattr(judged.tune, "STOP", tmp_path / "STOP")
    monkeypatch.setattr(judged.tune, "TRIALS", tmp_path)
    monkeypatch.setattr(judged.tune.time, "sleep", lambda s: None)
    monkeypatch.setattr(judged.study, "SLOWDOWN", judged.study.COSTS)
    monkeypatch.setattr(judged.study, "score", lambda out: (0, 1))

    def one_run(out, arm, pattern, setting):
        out.mkdir()
        (out / "k6-summary.json").write_text(json.dumps({"metrics": {"http_req_duration": {"values": {"p(95)": 300}}, "http_req_failed": {"values": {"rate": 0}}}}))
        ran.append(out)
        if len(ran) == 30:
            (tmp_path / "STOP").touch()
        if len(ran) == 40:
            (out / "INVALID").write_text("test")
    monkeypatch.setattr(judged.study, "one_run", one_run)
    assert not judged.run(math.inf) and len(ran) == 30
    with pytest.raises(SystemExit, match="60 runs"):
        judged.judge()
    (tmp_path / "STOP").unlink()
    assert judged.run(math.inf) and len(ran) == 91      # one was invalid and repeated
    assert json.loads((ran[-1] / "done").read_text())[2] in judged.PATTERNS
