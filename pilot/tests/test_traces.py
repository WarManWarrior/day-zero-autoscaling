import json
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT))
import traces


def test_only_apps_first_seen_after_a_day_count_busiest_first():
    calls = [("old", 50, 0), ("old", 90000, 0), ("small", 90000, 0), ("big", 90010, 10), ("big", 90031, 0), ("big", 90600, 0)]
    found = traces.new_apps(calls)
    assert [a[0] for a in found] == ["big", "small"]
    assert found[0][2][:2] == [1, 1] and sum(found[0][2]) == 2          # the last call came exactly 10 minutes after the first


def test_knots_start_at_zero_and_reach_the_peak():
    k = traces.knots([1, 2, 4] + [0] * 17, 1000)
    assert k[0] == [0, 0] and k[-1] == [600, 0]
    assert [15, 250] in k and [75, 1000] in k and max(r for _, r in k) == 1000


def test_saved_loads_follow_the_rule():
    for i in range(1, 6):
        d = json.loads((KIT / f"traces/launch-{i}.json").read_text())
        assert d["knots"] == traces.knots(d["calls_per_30_s"]) and d["first_call_second"] >= traces.DAY
        assert len(d["knots"]) == 121 and max(r for _, r in d["knots"]) == 1339
