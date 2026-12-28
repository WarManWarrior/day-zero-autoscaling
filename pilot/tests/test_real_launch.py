import json
import shutil
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT))
import campaign
import real_launch
import traces


@pytest.fixture
def kit(tmp_path, monkeypatch):
    for name in ("autoscalers", "traces"):
        shutil.copytree(KIT / name, tmp_path / name)
    pilot = {"chosen": {"hpa_cpu": "80", "hpa_rate": "291", "prophet": "15", "ours": "0.75", "reactive_costs": "0.65"},
             "capacity": {"v1": {"1": 388, "2": 804, "4": 1448, "8": 2268}}, "noise": {"1": [3.4, 0.0015]}}
    (tmp_path / "prep.json").write_text(json.dumps(pilot))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(campaign, "ROOT", real_launch.ROOT)
    monkeypatch.setattr(campaign, "STATE", real_launch.ROOT / "prep.json")
    monkeypatch.setattr(campaign, "sh", lambda *a, **k: None)
    monkeypatch.setattr(sys, "argv", ["real_launch.py"])
    return tmp_path


def test_every_autoscaler_gets_every_real_pattern_once_and_the_rule_is_applied(kit, monkeypatch, capsys):
    monkeypatch.setattr(campaign, "noise", lambda *a: None)

    def fake(folder, sit, arm, app, peak, **k):
        out = Path(folder) / sit / arm / str(app)
        out.mkdir(parents=True)
        (out / "knots.json").write_text(json.dumps(json.loads(Path(f"traces/launch-{app}.json").read_text())["knots"]))
        (out / "start.txt").write_text("0")
        late = 0 if arm == "ours" else 300
        (out / "pods.csv").write_text("epoch,ready_v1,ready_v2,allocated_pods\n" + "".join(f"{t},{1 if t < late else 4},0,4\n" for t in range(605)))
        (out / "done").touch()
    monkeypatch.setattr(campaign, "run", fake)
    with pytest.raises(SystemExit, match="25 runs are still"):
        real_launch.verdict()
    real_launch.main()
    real_launch.verdict()
    assert "REAL TRAFFIC: PASS" in capsys.readouterr().out


@pytest.mark.parametrize(("rival", "expected"), [((90, 90, 90, 0, 0), "PASS"), ((90, 90, 0, 0, 0), "FAIL"), ((190, 90, 90, 5, 0), "FAIL")])
def test_only_a_pattern_without_any_shortage_is_left_out(tmp_path, monkeypatch, rival, expected):
    (tmp_path / "capacity.json").write_text('{"v1": [[1, 100]]}')
    for arm in (*campaign.judge.COUNTED, "ours"):
        for app in range(1, 6):
            (tmp_path / "trace" / arm / str(app)).mkdir(parents=True)
    ours = (10, 10, 10, 5 if rival[3] else 0, 0)
    monkeypatch.setattr(campaign.judge, "score", lambda run, cap: ((ours if run.parent.name == "ours" else rival)[int(run.name) - 1], 1000))
    result = campaign.judge.main(tmp_path, situations=["trace"], zero_ties=True)
    assert (result == "PASS") == (expected == "PASS")


def test_it_stops_if_a_setting_is_no_longer_the_pilots(kit):
    campaign.edit("autoscalers/hpa_cpu/scaler.yaml", r"(averageUtilization: )\d+", 70)
    with pytest.raises(SystemExit, match="hpa_cpu no longer"):
        real_launch.main()


def test_the_peak_stands_for_600_users():
    assert traces.PEAK / 600 == pytest.approx(2.2, abs=0.05)
