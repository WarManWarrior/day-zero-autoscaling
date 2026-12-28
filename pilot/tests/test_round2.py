"""Second round: costs that depend on the number of pods, the live check, and the steps that run it."""
import csv
import json
import statistics as st
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT), str(KIT / "controllers")]
import campaign
import round2
from day_zero import DayZeroController, DayZeroPolicy, LiveCheck, RouteCosts, cores, parse_answered

FLAT = RouteCosts({"r_a": 0.001}, pod_cores=0.5, startup_seconds=15.0)
RISING = RouteCosts({"r_a": 0.001}, 0.5, 15.0, cpu_factor=((1, 1.0), (4, 1.0), (8, 2.0)))


def test_pods_are_priced_at_the_number_that_will_run():
    assert FLAT.pods_for(2.0, 1.0, 12) == pytest.approx(4)
    assert RISING.pods_for(2.0, 1.0, 12) == pytest.approx(4)
    n = RISING.pods_for(2.5, 1.0, 12)                      # 5 pods' worth alone, but each request costs more by then
    assert 5 < n < 12 and n == pytest.approx(2.5 * RISING.factor(n) / 0.5)
    assert RISING.pods_for(20.0, 1.0, 12) == pytest.approx(80)
    assert RISING.factor(30) == 2.0 and RISING.factor(0.2) == 1.0


@pytest.mark.parametrize("chance", [0.0, 2.0])                # 2.0 is the shop's setting: it must not change the pilot either
@pytest.mark.parametrize("situation", ["launch", "release"])
def test_without_the_new_parts_every_pilot_decision_is_the_same(situation, chance):
    """Replays all of the pilot's logged request rates through today's code."""
    if not (KIT / "runs" / situation).exists():
        pytest.skip("needs the pilot's raw data")
    for arm, fill, forecast in (("ours", 0.75, True), ("reactive_costs", 0.65, False)):
        for seed in "12345":
            version, compared, different = "v1", 0, 0
            policy = DayZeroPolicy(RouteCosts.load(KIT / "costs/v1.json"), fill=fill, forecast=forecast, chance=chance)
            for line in (KIT / "runs" / situation / arm / seed / "scaler.log").read_text().splitlines():
                d = json.loads(line) if line.startswith("{") else {}
                if d.get("event") == "costs_loaded":
                    policy.costs, version = RouteCosts.load(KIT / "costs/v2.json"), "v2"
                elif d.get("event") == "pod_ready":
                    policy.observe_startup(d["seconds"])
                elif d.get("event") == "decision":
                    got = policy.decide(d["time"], d["rates"], d["current"])
                    assert got["demand_cores"] == pytest.approx(d["demand_cores"])
                    # The log's clock and the controller's differ by milliseconds, which moves a forecast slightly.
                    assert got["expected_cores"] == pytest.approx(d["expected_cores"], rel=0.02)
                    different += got["pods"] != d["pods"]
                    compared += 1
            # The pilot's own code replays one decision differently too: 60 s of hold time measured on another clock than the log's.
            assert different == ((situation, arm, seed) == ("release", "ours", "4"))
            assert compared > 100 and version == {"launch": "v1", "release": "v2"}[situation]


def feed(check, policy, share, answered_per_second, pods=7, seconds=120, start=0.0, step=5.0):
    """Pods at this share of their limit for a while. Returns the times at which the check called them full."""
    ready, called = frozenset(f"p{i}" for i in range(pods)), []
    for i in range(int(seconds / step)):
        now = start + i * step
        taken = str(int(now // 15))                          # CPU readings come every 15 s
        use = (taken, {p: share * 0.5 for p in ready})
        if check.observe(now, ready, pods, use, {"r_a": answered_per_second * now}, policy.costs):
            called.append(now)
    return called


def test_full_pods_ask_for_one_more_and_keep_it():
    policy = DayZeroPolicy(FLAT, fill=0.75, forecast=False, check=LiveCheck())
    rates = {"r_a": 2500.0}                                  # the costs say 6.7 pods
    assert policy.decide(0.0, rates, 7)["pods"] == 7
    called = feed(policy.check, policy, 1.0, 1000)
    assert 60 <= called[0] <= 75                             # 30 s to settle, then 30 s of full pods
    assert policy.decide(called[0], rates, 7, full=True)["pods"] == 8
    assert all(policy.decide(called[0] + 5 * i, rates, 8)["pods"] == 8 for i in range(1, 60))


def test_one_more_pod_even_when_the_tolerance_would_hide_it():
    policy = DayZeroPolicy(FLAT, fill=0.75, forecast=False, check=LiveCheck())
    assert policy.decide(0.0, {"r_a": 3900.0}, 11, full=True)["pods"] == 12
    assert policy.decide(5.0, {"r_a": 4900.0}, 12, full=True)["pods"] == 12


def test_the_correction_has_a_limit():
    policy = DayZeroPolicy(FLAT, fill=0.75, forecast=False, check=LiveCheck())
    policy.decide(0.0, {"r_a": 100.0}, 5, full=True)
    assert policy.check.correction == 2.0
    assert feed(policy.check, policy, 1.0, 1000) == []


def test_with_room_to_spare_only_a_clear_difference_raises_the_costs():
    for used_over_expected, wanted in ((1.1, 1.0), (1.4, 1.4), (0.5, 1.0), (3.0, 2.0)):
        policy = DayZeroPolicy(FLAT, check=LiveCheck())
        served = 7 * 0.5 * 0.6 / 0.001 / used_over_expected
        assert feed(policy.check, policy, 0.6, served, seconds=200) == []
        assert policy.check.correction == pytest.approx(wanted, rel=0.03)


def test_a_change_of_pods_or_a_release_starts_again():
    policy = DayZeroPolicy(FLAT, check=LiveCheck())
    assert feed(policy.check, policy, 1.0, 1000, seconds=55) == []
    assert feed(policy.check, policy, 1.0, 1000, pods=8, start=55, seconds=55) == []
    policy.check.correction = 1.5
    policy.check.forget()
    assert policy.check.correction == 1.0


def test_pilot_readings_would_have_triggered_the_check():
    """The four pilot releases that stayed a pod short, as recorded. It can't show what would have happened next."""
    if not (KIT / "runs/release").exists():
        pytest.skip("needs the pilot's raw data")
    costs = RouteCosts.load(KIT / "costs/v2.json")
    for seed in (2, 3, 5):
        run, check, latest, called = KIT / f"runs/release/ours/{seed}", LiveCheck(), {}, []
        start = float((run / "start.txt").read_text())
        rows = [(datetime.fromisoformat(r["reading_time"].replace("Z", "+00:00")).timestamp() - start, r["pod"], float(r["cores"]))
                for r in csv.DictReader((run / "cpu.csv").open())]
        ready = frozenset(p for t, p, _ in rows if t > 200)
        assert len(ready) == 7
        for now in range(60, 300, 5):
            latest.update({p: (t, c) for t, p, c in rows if t <= now - 5 and p in ready})
            if len(latest) == 7:
                reading = (str(max(t for t, _ in latest.values())), {p: c for p, (_, c) in latest.items()})
                if check.observe(now, ready, 7, reading, {}, costs):
                    called.append(now)
        assert called and called[0] <= 150


def test_reading_cpu_and_answers():
    text = ('haproxy_backend_http_responses_total{proxy="r_a",code="2xx"} 7\nhaproxy_backend_http_responses_total{proxy="r_a",code="5xx"} 9\n'
            'haproxy_backend_http_responses_total{proxy="other",code="2xx"} 3\n')
    assert parse_answered(text) == {"r_a": 7.0}
    assert [cores(x) for x in ("250m", "500000000n", "2")] == pytest.approx([0.25, 0.5, 2])


def test_scaling_goes_on_when_cpu_cannot_be_read(tmp_path, capsys):
    path, now, count = tmp_path / "c.json", [0.0], [0.0]
    path.write_text(json.dumps({"cpu_seconds": {"r_a": 0.001}, "pod_cores": 0.5, "startup_seconds": 15}))
    class Cluster:
        replicas = 1
        def read_namespaced_deployment(self, *a): return SimpleNamespace(spec=SimpleNamespace(replicas=self.replicas))
        def patch_namespaced_deployment_scale(self, name, namespace, body): self.replicas = body["spec"]["replicas"]
        def list_namespaced_pod(self, *a, **k): return SimpleNamespace(items=[])
        def list_namespaced_custom_object(self, *a, **k): raise OSError("no metrics")
    api = Cluster()
    c = DayZeroController(DayZeroPolicy(FLAT, forecast=False, check=LiveCheck()), costs_path=path, metrics_url="", namespace="n", deployment="d",
                          label_selector="s", core_api=api, apps_api=api, metrics_api=api, clock=lambda: now[0],
                          fetch=lambda u: f'haproxy_backend_sessions_total{{proxy="r_a"}} {count[0]}\n')
    c.tick()
    now[0], count[0] = 5.0, 5000.0
    assert c.tick() == 3
    assert "check_error" in capsys.readouterr().out


def test_choose_applies_the_cpu_limit_in_each_situation():
    assert round2.choose([("a", [[0, 1.0], [0, 1.4]]), ("b", [[30, 1.2], [30, 1.2]])]) == "b"
    assert round2.choose([("a", [[10, 1.3], [10, 1.3]]), ("b", [[14, 1.1], [14, 1.1]])]) == "b"
    assert round2.choose([("a", [[0, 1.6]]), ("b", [[30, 1.5]])]) == "b"


def test_a_whole_round_in_order(tmp_path, monkeypatch):
    """Every stage with made-up runs: the counts, the order, and which settings each version ends up with."""
    if not (KIT / "runs/release").exists():
        pytest.skip("needs the pilot's raw data")
    for name in ("autoscalers", "costs"):
        campaign.shutil.copytree(KIT / name, tmp_path / name)
    (tmp_path / "runs").symlink_to(KIT / "runs")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(campaign, "ROOT", Path("round2"))
    monkeypatch.setattr(campaign, "STATE", Path("round2/prep.json"))
    monkeypatch.setattr(sys, "argv", ["round2.py"])
    done, commits = [], []
    monkeypatch.setattr(campaign.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="abc\n"))
    monkeypatch.setattr(round2, "sh", lambda *a: commits.append(a) if a[1] == "commit" else None)
    pilot = {v: dict(map(tuple, c)) for v, c in json.loads((KIT / "runs/capacity.json").read_text()).items()}
    per_request = {("v1", 1): 1.23, ("v1", 2): 1.24, ("v1", 4): 1.37, ("v1", 8): 1.76,
                   ("v2", 1): 1.95, ("v2", 2): 2.01, ("v2", 4): 2.15, ("v2", 8): 2.72, ("v2", 12): 3.16}
    monkeypatch.setattr(campaign, "cpu_per_request", lambda out: per_request.get((out.parts[2][:2], int(out.parts[2].split("-")[1])), 1) / 1000
                        if "cost-runs" in out.parts else 1.0)

    def fake(folder, sit, arm, seed, peak, **env):
        out = Path(folder) / sit / arm / str(seed)
        done.append((str(folder), sit, arm, seed, (Path("autoscalers") / arm / "settings.env").read_text() if arm != "fixed" and
                     (Path("autoscalers") / arm / "settings.env").exists() else ""))
        out.mkdir(parents=True, exist_ok=True)
        ok = arm != "fixed" or "capacity" not in str(folder) or peak <= pilot[env["VERSION"]][env["REPLICAS"]]
        metric = {"http_req_duration": {"p(95)": 5 if ok else 900}, "http_req_failed": {"rate": 0}, "http_reqs": {"count": 1000}}
        (out / "k6-summary.json").write_text(json.dumps({"metrics": {k: {"values": v} for k, v in metric.items()}}))
        (out / "knots.json").write_text("[[0, 1339], [600, 1339]]")
        (out / "start.txt").write_text("0")
        ready = "5,0" if sit == "launch" else "0,9"
        (out / "pods.csv").write_text("epoch,ready_v1,ready_v2,allocated_pods\n" + "".join(f"{t},{ready},9\n" for t in range(-5, 605)))
        (out / "v1-cpu.csv").write_text("second,cores\n")
        (out / "done").touch()
        return out
    monkeypatch.setattr(campaign, "run", fake)
    round2.main()

    folders = [d[0] for d in done]
    tuning = [d for d in done if d[0].startswith("round2/tuning")]
    runs = [d for d in done if d[0] == "round2/runs"]
    assert (len(tuning), len(runs)) == (33, 75)
    assert [c[3].split("\n")[0][:20] for c in commits] == ["Second round: costs ", "Second round: freeze"]
    assert max(i for i, f in enumerate(folders) if "cost-runs" in f) < min(i for i, f in enumerate(folders) if "capacity" in f)
    assert {d[2] for d in tuning[-3:]} == {"hpa_rate_reset"} and all(d[1] == "release" for d in tuning[-3:])
    state = json.loads(Path("round2/prep.json").read_text())
    fill = lambda arm: (Path("autoscalers") / arm / "settings.env").read_text().split("FILL=")[1].split()[0]
    assert fill("ours2") == fill("ours2_costs") == fill("ours2_no_forecast") == str(state["chosen"]["ours2_costs"])
    assert fill("ours2_old_costs") == fill("ours2_old_costs_check")
    for seed in round2.SEEDS:                                # every autoscaler meets every seed once in each of its situations
        block = [(d[1], d[2]) for d in runs if d[3] == seed]
        assert len(block) == len(set(block)) == 15
    monkeypatch.setattr(round2.judge, "main", lambda *a: "FAIL")
    with pytest.raises(SystemExit, match="doesn't call"):
        round2.more(state)
    monkeypatch.setattr(round2.judge, "main", lambda *a: "ADD 5 RUNS")
    round2.more(state)
    round2.more(state)
    assert len([d for d in done if d[0] == "round2/runs" and d[3] > 15]) == 150 and len(state["order"]) == 150
    assert st.median(state["fills"]) == state["fills"][1]
    assert state["fills"][-1] <= 1


def test_the_mix_is_the_one_in_load_js():
    text = (KIT / "load.js").read_text()
    assert all(f"['/{r[2:]}', {share:.2f}]" in text for r, share in round2.MIX.items())


def test_no_verdict_before_every_run_is_done(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="still to be done"):
        round2.verdict({"order": [["launch", "ours2", 11]]})
