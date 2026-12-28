import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import campaign
from test_judge import make_run


@pytest.mark.parametrize(("limit", "guess"), [(350, 350), (350, 900), (1400, 350), (90, 350)])
def test_search_finds_the_highest_rate_within_5_percent(limit, guess):
    found = campaign.search(lambda rate, repeat: rate <= limit, guess)
    assert limit / 1.05 - 1 <= found <= limit


def test_search_drops_a_rate_that_fails_its_repeat():
    assert campaign.search(lambda rate, repeat: rate <= (350 if repeat == 1 else 300), 340) <= 300


def test_choose_follows_the_tuning_rule():
    assert campaign.choose([("a", 40, 1.2), ("b", 20, 1.3), ("c", 10, 1.4)]) == "b"      # c uses too much CPU
    assert campaign.choose([("a", 24, 1.1), ("b", 20, 1.3)]) == "a"                      # tie within 5 s: less CPU
    assert campaign.choose([("a", 24, 1.5), ("b", 20, 1.6)]) == "a"                      # none fits: least CPU


def test_settings_match_the_autoscaler_files(monkeypatch):
    root = Path(campaign.__file__).parent
    monkeypatch.setattr(Path, "write_text", lambda self, text: None)
    for arm, (pattern, file, values) in campaign.settings({"capacity": {"v1": {"1": 350}}}).items():
        campaign.edit(root / "autoscalers" / arm / file, pattern, values[0])


def test_ideal_cpu_uses_the_smallest_pod_count(tmp_path):
    (tmp_path / "knots.json").write_text(json.dumps([[0, 1000], [600, 1000]]))
    assert campaign.ideal_cpu(tmp_path, {"v1": [[1, 350], [12, 4200]]}) == 3 * 0.5 * 600


def test_cpu_per_request_reads_cadvisor_lines(tmp_path):
    line = 'container_cpu_usage_seconds_total{container="app",namespace="pilot"} '
    (tmp_path / "cpu-before.txt").write_text(line + "2.5 1798307859312\n")
    (tmp_path / "cpu-after.txt").write_text(line + "12.5 1798307999312\n")
    values = {"p(95)": 1, "rate": 0, "count": 1000}
    metrics = {k: {"values": values} for k in ("http_req_duration", "http_req_failed", "http_reqs")}
    (tmp_path / "k6-summary.json").write_text(json.dumps({"metrics": metrics}))
    assert campaign.cpu_per_request(tmp_path) == pytest.approx(0.01)


def test_a_failed_interference_check_stops_restarts_until_it_is_accepted():
    state = {"interference": {"change_p95": 0.108, "change_cpu_per_request": 0.089}}
    with pytest.raises(SystemExit, match="more than 5%"):
        campaign.interference(state)
    state["interference"]["accepted"] = "who, when and why"
    campaign.interference(state)


def test_a_finished_run_is_neither_repeated_nor_waited_for(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    waits, starts = [], []
    monkeypatch.setattr(campaign.time, "sleep", waits.append)

    def start(*cmd, env):
        starts.append(cmd)
        (tmp_path / "noise/flat/fixed/1").mkdir(parents=True)

    monkeypatch.setattr(campaign, "sh", start)
    for _ in range(2):
        campaign.run("noise", "flat", "fixed", 1, 10, rest=120)
    assert len(starts) == 1 and waits == [120]


def test_a_run_whose_autoscaler_stopped_working_is_rejected(tmp_path):
    def log(times):
        (tmp_path / "scaler.log").write_text("a warning\n" + "".join(json.dumps({"time": 1000 + t, "event": "decision"}) + "\n" for t in times))
        return campaign.broken(tmp_path, "ours")

    def hpa(*active):
        conditions = [{"type": "ScalingActive", "status": s} for s in active]
        (tmp_path / "hpa.json").write_text(json.dumps({"items": [{"status": {"conditions": conditions}}] if active else []}))
        return campaign.broken(tmp_path, "hpa_cpu")

    (tmp_path / "start.txt").write_text("1000\n")
    assert log(range(-60, 605, 5)) is None
    assert "300 s" in log(range(-60, 301, 5))                       # died half way
    assert "600 s" in log([])                                       # only errors
    assert "105 s" in log([*range(0, 201, 5), *range(305, 600, 5)])   # froze, then carried on
    assert hpa("True") is None
    assert hpa("False") and hpa()


def test_an_invalid_run_is_kept_and_repeated_after_a_pause(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    waits, tries = [], []
    monkeypatch.setattr(campaign.time, "sleep", waits.append)

    def start(*cmd, env):
        out = tmp_path / "runs/launch/ours/1"
        out.mkdir(parents=True)
        tries.append(1)
        if len(tries) > 1:                                          # the first try leaves no files at all
            make_run(out)
            (out / "scaler.log").write_text("".join(json.dumps({"time": 1000 + t, "event": "decision"}) + "\n" for t in range(0, 600, 5)))

    monkeypatch.setattr(campaign, "sh", start)
    campaign.run("runs", "launch", "ours", 1, 10)
    assert len(tries) == 2 and waits == [120, 0] and len(list((tmp_path / "discarded").iterdir())) == 1


def test_saving_waits_while_another_program_holds_the_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(campaign.time, "sleep", lambda s: None)
    replace, tries = campaign.os.replace, []

    def held(new, old):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError
        replace(new, old)

    monkeypatch.setattr(campaign.os, "replace", held)
    campaign.save({"a": 1})
    assert campaign.load_state() == {"a": 1} and len(tries) == 3
