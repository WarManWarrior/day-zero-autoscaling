import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summarise
from test_judge import CAPACITY, make_run


def test_shows_tuning_but_hides_an_unfinished_pilot_and_uses_the_measured_minutes(tmp_path, monkeypatch):
    whole, measured = {"p(95)": 111, "med": 1}, {"p(95)": 222, "med": 2}
    metrics = {"http_req_duration": whole, "http_req_duration{phase:measured}": measured, "http_req_failed": {"rate": 0}, "http_reqs": {"count": 7}}
    for folder in ("tuning/ours-0.75/launch/ours/101", "runs/release/ours/1"):
        (tmp_path / folder).mkdir(parents=True)
        run = make_run(tmp_path / folder)
        (run / "env.txt").write_text("PEAK=1300 REPLICAS= VERSION=v1\n")
        (run / "k6-summary.json").write_text(json.dumps({"metrics": {k: {"values": v} for k, v in metrics.items()}}))
        (run / "done").touch()
    (tmp_path / "prep.json").write_text(json.dumps({"capacity": {v: {str(n): r for n, r in c} for v, c in CAPACITY.items()}}))
    monkeypatch.chdir(tmp_path)
    summarise.main()
    rows = [line for line in (tmp_path / "results/README.md").read_text().splitlines() if line.startswith("| [")]
    tuning, pilot = sorted(rows, key=lambda line: "PILOT" in line)
    assert "| 20 s | 1200 | 222.0 ms |" in tuning
    assert "| hidden | hidden | hidden | hidden |" in pilot
