import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import judge
import plot
from test_judge import CAPACITY, make_run


def test_pods_needed_agrees_with_the_judge():
    for rate in range(0, 4300, 50):
        for ready in ({"v1": 3, "v2": 0}, {"v1": 0, "v2": 6}, {"v1": 4, "v2": 2}, {"v1": 0, "v2": 0}):
            if rate:
                assert judge.is_short(rate, ready, CAPACITY) == (sum(ready.values()) < plot.needed(rate, ready, CAPACITY))


def test_draws_every_graph(tmp_path):
    root, out = tmp_path / "runs", tmp_path / "graphs"
    metrics = {"http_req_duration{phase:measured}": {"values": {"p(95)": 20, "p(99)": 40}},
               "http_req_failed{phase:measured}": {"values": {"rate": 0}}}
    for arm in plot.NAMES:
        for seed in ("1", "10", "2"):
            (root / "launch" / arm / seed).mkdir(parents=True)
            run = make_run(root / "launch" / arm / seed)
            (run / "k6-summary.json").write_text(json.dumps({"metrics": metrics}))
    assert plot.seeds_of(root / "launch" / "ours") == ["1", "2", "10"]
    assert sum(s[3] for s in plot.timeline(root / "launch" / "ours" / "1", CAPACITY)) == 20
    plot.over_time(root, "launch", CAPACITY, out, "")
    plot.summary(root, ["launch"], CAPACITY, out, "")
    plot.supporting(root, ["launch"], out, "")
    assert len(list(out.glob("*.png"))) == 3
