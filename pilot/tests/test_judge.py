import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import judge

CAPACITY = {"v1": [[1, 350], [12, 4200]], "v2": [[1, 175], [12, 2100]]}


def make_run(folder, missing=()):
    """Ten minutes at 1,300 requests/s; 3 pods (too few) for the first 20 s, then 4 (enough)."""
    (folder / "knots.json").write_text(json.dumps([[0, 1300], [600, 1300]]))
    (folder / "start.txt").write_text("1000")
    rows = [f"{1000.5 + t},{3 if t < 20 else 4},0,4" for t in range(600) if t not in missing]
    (folder / "pods.csv").write_text("\n".join(["epoch,ready_v1,ready_v2,allocated_pods", *rows]))
    return folder


def test_counts_seconds_short_and_core_seconds(tmp_path):
    assert judge.score(make_run(tmp_path), CAPACITY) == (20, 1200)


def test_fills_a_gap_of_three_seconds(tmp_path):
    assert judge.score(make_run(tmp_path, {100, 101, 102}), CAPACITY) == (20, 1200)


@pytest.mark.parametrize("missing", [range(100, 104), range(60, 600)])
def test_rejects_longer_gaps_and_a_recorder_that_stopped(tmp_path, missing):
    with pytest.raises(SystemExit, match="invalid"):
        judge.score(make_run(tmp_path, set(missing)), CAPACITY)


def test_rejects_a_run_marked_invalid(tmp_path):
    (make_run(tmp_path) / "INVALID").touch()
    with pytest.raises(SystemExit, match="INVALID"):
        judge.score(tmp_path, CAPACITY)


@pytest.mark.parametrize(("cut", "saved", "cpu", "wins", "n", "expected"), [
    (0.30, 10, 1.10, 5, 5, "PASS"),
    (0.30, 9, 1.10, 5, 5, "FAIL"),
    (0.30, 10, 1.11, 5, 5, "ADD 5 RUNS"),
    (0.30, 10, 1.10, 4, 5, "ADD 5 RUNS"),
    (0.15, 10, 1.20, 3, 5, "ADD 5 RUNS"),
    (0.14, 10, 1.00, 5, 5, "FAIL"),
    (1 - 23.8 / 34, 10.2, 1.10, 5, 5, "PASS"),                # exactly 30%, which the computer rounds to just below
    (0.61, 16.4 - 6.4, 1.10, 5, 5, "PASS"),                  # exactly 10 s, likewise
    (0.30, 10, 1.10, 9, 10, "PASS"),
    (0.30, 10, 1.10, 8, 10, "FAIL"),
])
def test_confirmed_success_rule(cut, saved, cpu, wins, n, expected):
    assert judge.verdict(cut, saved, cpu, wins, n) == expected
