"""Run the second round unattended (docs/SECOND_ROUND.md). It works like campaign.py, whose steps it reuses, and keeps everything in round2/.

usage: nohup python3 round2.py >> round2/log.txt 2>&1 &      (from this folder, cluster and KEDA running, both app images built)
       python3 round2.py judge       only when every run is done; also gives the verdict with capacities 5% lower and higher
       python3 round2.py more        five more seeds for every autoscaler, once, and only if the verdict is ADD 5 RUNS
Safe to restart: finished runs are never repeated. Order: costs with several pods (committed), capacities for judging, interference,
Prophet's history, noise, tuning, noise, freeze (committed), comparison, noise.
"""
import json
import random
import shutil
import statistics as st
import subprocess
import sys
from pathlib import Path

import campaign
import judge
from campaign import say, sh

sys.path.insert(0, str(Path(__file__).resolve().parent / "controllers"))
from day_zero import DayZeroPolicy, RouteCosts  # noqa: E402

ROOT, OURS = Path("round2"), "ours2"
RIVALS = {"launch": ("hpa_cpu", "hpa_rate", "prophet"), "release": ("hpa_cpu", "hpa_rate", "hpa_rate_reset", "prophet")}
OWN = {"launch": ("ours2", "ours2_costs", "ours2_old_costs", "ours2_no_forecast"),
       "release": ("ours2", "ours2_costs", "ours2_old_costs", "ours2_old_costs_check")}
SEEDS, MORE_SEEDS = [11, 12, 13, 14, 15], [16, 17, 18, 19, 20]
COMPARED = len(SEEDS) * sum(len(OWN[s]) + len(RIVALS[s]) for s in RIVALS)
TUNING_SEED, HISTORY_SEED = {"launch": 201, "release": 202}, 203
PEAK = 1339                                                      # the pilot's, so that both rounds face the same load
MIX = {"r_health": 0.10, "r_pbkdf2": 0.25, "r_matrix": 0.35, "r_buffer": 0.30}      # load.js
COST_PODS, COST_LOAD, COST_REPEATS = {"v1": (1, 2, 4, 8), "v2": (1, 2, 4, 8, 12)}, 0.9, 3
FILLS = [round(0.50 + 0.05 * i, 2) for i in range(10)]
FILL, SHARED_FILL = r"(^FILL=)[\d.]+", {"ours2_costs": ("ours2", "ours2_no_forecast"), "ours2_old_costs": ("ours2_old_costs_check",)}


def commit(message, *paths):
    sh("git", "add", *map(str, paths))
    if subprocess.run(["git", "diff", "--cached", "--quiet"], check=False).returncode:
        sh("git", "commit", "-m", message + "\n\nMade by round2.py.")


def measure_costs(state):
    """CPU per request with several pods, as a multiple of what the sandbox costs predict for the same mix. The load is 90% of what the
    pilot found those pods could carry."""
    carried = {v: dict(map(tuple, c)) for v, c in json.loads(Path("runs/capacity.json").read_text()).items()}
    for version, counts in COST_PODS.items():
        out = ROOT / f"costs/{version}.json"
        if out.exists():
            continue
        alone, seen = json.loads(Path(f"costs/{version}.json").read_text()), {}
        predicted = sum(share * alone["cpu_seconds"][r] for r, share in MIX.items())
        for pods in counts:
            rate = round(COST_LOAD * carried[version][pods])
            runs = [campaign.run(ROOT / f"cost-runs/{version}-{pods}-{i}", "flat", "fixed", 1, rate, REPLICAS=pods, VERSION=version, IDLE=10)
                    for i in range(1, COST_REPEATS + 1)]
            seen[pods] = {"requests_per_second": rate, "cpu_per_request": [campaign.cpu_per_request(r) for r in runs]}
        factor = [[n, st.median(x["cpu_per_request"]) / predicted] for n, x in seen.items()]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({**alone, "cpu_factor": factor, "measured_with_several_pods": seen}, indent=2))
        say(f"COSTS {version}: times the sandbox's prediction, by pods: {[(n, round(f, 2)) for n, f in factor]}")
    if "costs_committed" not in state:
        commit("Second round: costs measured with several pods, before the capacities used for judging", ROOT / "costs")
        state["costs_committed"] = True
        campaign.save(state)


def settled(costs, fill, situation, seed):
    """Pods this policy would end on, given the request rates our method logged in one pilot run. Arithmetic, not a run."""
    run = Path("runs") / situation / "ours" / str(seed)
    start, pods = float((run / "start.txt").read_text()), {"launch": 4, "release": 8}[situation]
    policy = DayZeroPolicy(costs, fill=fill)
    for line in (run / "scaler.log").read_text().splitlines():
        d = json.loads(line) if line.startswith("{") else {}
        if d.get("event") == "decision" and 100 < d["time"] - start < 590:
            pods = policy.decide(d["time"], d["rates"], pods)["pods"]
    return pods


def fills():
    """Three fill targets to try with the new costs. The middle one comes closest to one pod more than needed in both situations, with the
    pilot's rates and the 4 and 8 pods its load tests called for. A tie goes to more spare room."""
    def off(fill):
        return sum(abs(st.median(settled(RouteCosts.load(ROOT / f"costs/{v}.json"), fill, sit, s) for s in range(1, 6)) - (need + 1))
                   for sit, v, need in (("launch", "v1", 4), ("release", "v2", 8)))
    middle = min(FILLS, key=lambda f: (off(f), f))
    return [round(middle + d, 2) for d in (-0.05, 0, 0.05)]


def settings(state):
    """What is tuned: {autoscaler: (file, pattern, three values)}."""
    v1_pod = state["capacity"]["v1"]["1"]
    v2 = RouteCosts.load(ROOT / "costs/v2.json")
    v2_pod = v2.pod_cores / (v2.factor(8) * sum(share * v2.cpu_seconds[r] for r, share in MIX.items()))
    return {"ours2_costs": ("settings.env", FILL, state["fills"]),
            "ours2_old_costs": ("settings.env", FILL, [0.65, 0.75, 0.85]),
            "hpa_cpu": ("scaler.yaml", r"(averageUtilization: )\d+", [60, 70, 80]),
            "hpa_rate": ("scaler.yaml", r'(threshold: ")\d+', [round(v1_pod * s) for s in (0.65, 0.75, 0.85)]),
            "prophet": ("settings.env", r"(^TARGET=)[\d.]+", [0.6, 0.7, 0.8]),
            "hpa_rate_reset": ("settings.env", r"(^V2_RATE=)\d+", [round(v2_pod * s) for s in (0.75, 0.85, 0.95)])}


def choose(tried):
    """tried: [(setting, [[seconds short, CPU / ideal CPU] for each situation])]. The limit on CPU holds in each situation."""
    rows = [(v, st.mean(x[0] for x in r), st.mean(x[1] for x in r), max(x[1] for x in r)) for v, r in tried]
    fits = [r for r in rows if r[3] <= campaign.MAX_EXTRA_CPU]
    if not fits:
        return min(rows, key=lambda r: r[2])[0]
    least = min(r[1] for r in fits)
    return min((r for r in fits if r[1] <= least + campaign.TIE_SECONDS), key=lambda r: r[2])[0]


def tune(state):
    cap, table = campaign.judge_capacity(state), settings(state)
    scores = state["tuning"] = {}

    def group(arms, situations):
        jobs = [(a, v, sit) for a in arms for v in table[a][2] for sit in situations]
        random.Random(2).shuffle(jobs)
        got = {}
        for arm, value, sit in jobs:
            file, pattern, _ = table[arm]
            campaign.edit(f"autoscalers/{arm}/{file}", pattern, value)
            out = campaign.run(ROOT / f"tuning/{arm}-{value}", sit, arm, TUNING_SEED[sit], PEAK, rest=30)
            short, cpu = judge.score(out, cap)
            got[arm, value, sit] = [short, cpu / campaign.ideal_cpu(out, cap, {"launch": "v1", "release": "v2"}[sit])]
        for arm in arms:
            file, pattern, values = table[arm]
            scores[arm] = {str(v): {sit: got[arm, v, sit] for sit in situations} for v in values}
            best = choose([(v, list(scores[arm][str(v)].values())) for v in values])
            chosen[arm] = best
            for same in (arm, *SHARED_FILL.get(arm, ())):
                campaign.edit(f"autoscalers/{same}/{file}", pattern, best)
            say(f"TUNED {arm}: {best} from {scores[arm]}")

    chosen = {}
    group([a for a in table if a != "hpa_rate_reset"], ("launch", "release"))
    group(["hpa_rate_reset"], ("release",))            # last, because until the release it uses the target chosen for hpa_rate
    state["chosen"] = chosen
    campaign.save(state)


def shuffled(seeds):
    rng, order = random.Random(20261228 + seeds[0]), []
    for seed in seeds:
        block = [[sit, arm, seed] for sit in RIVALS for arm in (*OWN[sit], *RIVALS[sit])]
        rng.shuffle(block)
        order += block
    return order


def freeze(state):
    state["order"] = shuffled(SEEDS)
    campaign.save(state)
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs/capacity.json").write_text(json.dumps(campaign.judge_capacity(state)))
    commit("Second round: freeze the tuned settings, capacities and run order before the first comparison run",
           "autoscalers", campaign.STATE, ROOT / "runs/capacity.json", ROOT / "history.csv")
    state["frozen"] = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    campaign.save(state)
    say(f"FROZEN at {state['frozen']}")


def interference(state):
    """The design says beforehand that a failure is reported with the results and doesn't stop the round."""
    try:
        campaign.interference(state)
    except SystemExit:
        if "interference" not in state:
            raise                                      # something else stopped it
        state["interference"]["accepted"] = "docs/SECOND_ROUND.md, written before the check: a failure is reported with the results"
        campaign.save(state)
        campaign.check_interference(state)


def verdict(state):
    left = [o for o in state.get("order", [0]) if not o or not (ROOT / "runs" / o[0] / o[1] / str(o[2]) / "done").exists()]
    if left:
        raise SystemExit(f"{len(left)} runs are still to be done; no comparison before then")
    for scale in (0.95, 1.05):
        judge.main(ROOT / "runs", OURS, RIVALS, f"Not the verdict: if capacities were {scale:.2f} times those measured", scale)
    return judge.main(ROOT / "runs", OURS, RIVALS, "SECOND ROUND")


def more(state):
    """The rule's five more runs. Asking again after a restart only finishes them."""
    if "more" not in state:
        if verdict(state) != "ADD 5 RUNS":
            raise SystemExit("the rule doesn't call for more runs")
        state["more"] = shuffled(MORE_SEEDS)
        state["order"] += state["more"]
        campaign.save(state)
        commit("Second round: five more seeds, called for by the near-miss rule", campaign.STATE)
    compare(state)


def compare(state):
    for n, (sit, arm, seed) in enumerate(state["order"]):
        campaign.run(ROOT / "runs", sit, arm, seed, PEAK, rest=120)
        say(f"SECOND ROUND {n + 1} of {len(state['order'])} done")


def main():
    state = campaign.load_state()
    if sys.argv[1:] == ["judge"]:
        return verdict(state)
    if sys.argv[1:] == ["more"]:
        return more(state)
    ROOT.mkdir(exist_ok=True)
    measure_costs(state)
    if "fills" not in state:
        state["fills"] = fills()
        campaign.save(state)
        say(f"FILL targets to try with the new costs: {state['fills']}")
    state["peak"] = PEAK
    for version, counts in campaign.PODS.items():
        for pods in counts:
            campaign.capacity(state, version, pods)
    interference(state)
    if not (ROOT / "history.csv").exists():
        out = campaign.run(ROOT / "history-run", "history", "record_history", HISTORY_SEED, PEAK)
        shutil.copy(out / "v1-cpu.csv", ROOT / "history.csv")
    campaign.noise(state, [1, 2])
    if "chosen" not in state:
        tune(state)
    campaign.noise(state, [3, 4])
    if "frozen" not in state:
        freeze(state)
    compare(state)
    campaign.noise(state, [5, 6])
    say("ALL RUNS DONE. Next: python3 round2.py judge")


if __name__ == "__main__":
    campaign.ROOT, campaign.STATE = ROOT, ROOT / "prep.json"
    campaign.os.environ["HISTORY"] = str(ROOT / "history.csv")     # Prophet's history for this round
    main()
