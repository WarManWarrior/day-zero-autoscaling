"""Run the whole pilot unattended, stage by stage. Safe to restart: finished runs are never repeated.

usage: nohup python3 campaign.py >> campaign.log 2>&1 &      (from this folder, cluster and KEDA running)
Stages: overload check, load tests, sandbox costs, interference check, Prophet history, noise, tuning,
freeze (a git commit), pilot. It stops with a message if a check in the protocol fails.
Set COST_PYTHON to a Python with CloudForge 36a3c8f, and COST_DOCKER_HOST if the sandbox needs another Docker engine.
"""
import json
import math
import os
import random
import re
import shutil
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

import judge

ARMS = ["hpa_cpu", "hpa_rate", "prophet", "ours", "reactive_costs"]
PODS = {"v1": [1, 2, 4, 8], "v2": [8, 1, 2, 4, 12]}
SEEDS, TUNING_SEEDS, SITUATIONS = [1, 2, 3, 4, 5], [101, 102], ["launch", "release"]
MAX_P95_MS, MAX_FAILED, STEP = 250, 0.005, 1.05          # what counts as carrying a rate, and the search's precision
MAX_EXTRA_CPU, TIE_SECONDS = 1.35, 5                     # tuning rule
SILENT = 60                                              # longest an autoscaler may go without a decision
STATE = Path("prep.json")
ROOT = Path(".")                                         # the second round keeps its own folder


def say(text):
    print(time.strftime("%F %T"), text, flush=True)


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(state):
    text, new = json.dumps(state, indent=1), STATE.with_suffix(".tmp")
    new.write_text(text)
    for _ in range(30):
        try:
            os.replace(new, STATE)      # a crash while writing can't damage the old file
            return
        except OSError:                 # a Windows program, such as antivirus, has it open for a moment
            time.sleep(1)
    STATE.write_text(text)


def sh(*cmd, env=None):
    subprocess.run(cmd, check=True, env={**os.environ, **(env or {})})


def broken(out, arm):
    """Why this run's autoscaler can't be judged, or None. The same demand on all five: still working when the load ends. The three
    that keep a log must also have made a decision at least every SILENT seconds of the measured time."""
    if arm.startswith("hpa_"):
        found = json.loads((out / "hpa.json").read_text())["items"]
        active = [c["status"] for h in found for c in h["status"].get("conditions", []) if c["type"] == "ScalingActive"]
        return None if active == ["True"] else f"the Kubernetes autoscaler had no working metric at the end: {active}"
    start = float((out / "start.txt").read_text())
    lines = [json.loads(x) for x in (out / "scaler.log").read_text().splitlines() if x.startswith("{")]
    times = [0, *(x["time"] - start for x in lines if x.get("event") == "decision" and 0 < x["time"] - start < judge.WINDOW), judge.WINDOW]
    gap = max(b - a for a, b in zip(times, times[1:]))
    return None if gap <= SILENT else f"the autoscaler made no decision for {gap:.0f} s"


def run(folder, situation, arm, seed, peak, allow_invalid=False, rest=0, **env):
    """One test run, then `rest` seconds of quiet. A run that broke for reasons in the protocol is kept in discarded/ and repeated."""
    out = Path(folder) / situation / arm / str(seed)
    for attempt in range(3):
        if (out / "done").exists():
            return out
        if attempt:
            time.sleep(120)          # let a short Docker or cluster outage pass
        if out.exists():
            keep = ROOT / "discarded" / f"{int(time.time())}-{'-'.join(out.parts)}"
            keep.parent.mkdir(exist_ok=True)
            shutil.move(out, keep)
            say(f"discarded {out}; kept in {keep}")
        say(f"run {out} at {peak}/s")
        try:
            # "timeout" also stops what the script started, so a run that hangs can't leave its autoscaler or load running.
            sh("timeout", "-k", "60", "6000", "./run_one.sh", situation, arm, str(seed),
               env={"PEAK": str(peak), "RUNS": str(folder), **{k: str(v) for k, v in env.items()}})
        except subprocess.CalledProcessError as e:
            say(f"attempt {attempt + 1} failed: {e}")
            continue
        if situation in (*SITUATIONS, "trace"):
            try:
                if arm != "fixed" and (why := broken(out, arm)):
                    (out / "INVALID").write_text(f"INVALID: {why}\n")
                judge.score(out, {v: [[1, 1]] for v in PODS})      # raises if the recording has a gap or is INVALID
            except (SystemExit, OSError, ValueError, KeyError) as e:      # the last three: a file is missing or incomplete
                say(f"attempt {attempt + 1}: {e}")
                continue
        elif (out / "INVALID").exists() and not allow_invalid:
            continue
        (out / "done").touch()
        time.sleep(rest)
        return out
    raise SystemExit(f"STOPPED: {out} failed three times")


def k6(out):
    m = json.loads((out / "k6-summary.json").read_text())["metrics"]
    return m["http_req_duration"]["values"]["p(95)"], m["http_req_failed"]["values"]["rate"], m["http_reqs"]["values"]["count"]


def search(carries, guess):
    """Highest rate that `carries`, to within 5%, with the passing rate confirmed by a second test."""
    good, bad, rate = 0, math.inf, guess
    while True:
        if carries(rate, 1):
            good = rate
        else:
            bad = rate
        if good and bad / good <= STEP:
            if carries(good, 2):
                return good
            good, bad = 0, good
        rate = round(good * 1.15) if bad == math.inf else round(math.sqrt(good * bad)) if good else round(bad / 1.15)
        if rate in (good, bad):
            rate = good + 1
            if rate >= bad:
                return good
        if rate < 5:
            raise SystemExit("STOPPED: a pod can't carry even 5 requests/s")


def capacity(state, version, pods, tag=""):
    known = state.setdefault("capacity" + tag, {}).setdefault(version, {})
    if str(pods) in known:
        return known[str(pods)]
    per_pod = [r / int(n) for n, r in known.items()]
    guess = round(pods * per_pod[-1]) if per_pod else round(pods * (350 if version == "v1" else 175))

    def carries(rate, repeat):
        out = run(ROOT / f"capacity/{version}{tag}-{pods}-{rate}-{repeat}", "flat", "fixed", 1, rate, allow_invalid=True,
                  REPLICAS=pods, VERSION=version, IDLE=10)
        p95, failed, _ = k6(out)
        ok = p95 <= MAX_P95_MS and failed < MAX_FAILED and not (out / "INVALID").exists()
        say(f"{version}, {pods} pods, {rate}/s: p95 {p95:.0f} ms, {failed:.2%} failed -> {'carries' if ok else 'too much'}")
        return ok

    known[str(pods)] = search(carries, guess)
    save(state)
    say(f"CAPACITY {version}, {pods} pods: {known[str(pods)]}/s")
    return known[str(pods)]


def cost_env():
    host = os.environ.get("COST_DOCKER_HOST")
    return {"DOCKER_HOST": host} if host else {}


def build_v2(rules):
    app = Path("app/app_v2.py")
    app.write_text(re.sub(r"^RULES = \d+", f"RULES = {rules}", app.read_text(), flags=re.M))
    build = ["docker", "build", "-q", "--build-arg", "VERSION=v2", "-t", "pilot-app:v2", "app"]
    sh(*build)
    sh("k3d", "image", "import", "pilot-app:v2", "-c", "pilot")
    if cost_env():
        sh(*build, env=cost_env())


def set_rules(state):
    """Find the rule count that makes v2 at 8 pods carry half as much per pod as v1 at 4 pods, within 5%."""
    target = state["capacity"]["v1"]["4"] / 4 / 2
    points, rules = [(1, 1 / (2 * target))], state.get("rules_tried", 36)        # one rule costs about the same as v1
    for _ in range(5):
        build_v2(rules)
        state["rules_tried"] = rules
        got = capacity(state, "v2", 8, tag=f"-rules{rules}") / 8
        say(f"RULES {rules}: v2 carries {got / target:.2f} of the target")
        if abs(got / target - 1) <= 0.05:
            state["rules"] = rules
            state["capacity"]["v2"] = {"8": round(got * 8)}
            save(state)
            return
        points.append((rules, 1 / got))
        (r0, c0), (r1, c1) = points[0], points[-1]
        rules = max(2, round(r0 + (1 / target - c0) * (r1 - r0) / (c1 - c0)))
    raise SystemExit("STOPPED: couldn't set v2 to twice the cost of v1")


def cpu_per_request(out):
    def total(name):
        rows = (line.rsplit(" ", 2) for line in (out / name).read_text().splitlines())
        return sum(float(r[1] if len(r) == 3 and r[2].isdigit() and len(r[2]) > 11 else r[-1]) for r in rows)
    return (total("cpu-after.txt") - total("cpu-before.txt")) / k6(out)[2]


def spread(values):
    return (max(values) - min(values)) / st.median(values)


def interference(state):
    """Does more load on processors 10-13 slow the app on 0-9?"""
    if "interference" in state:
        return check_interference(state)
    rate, seen = round(0.7 * state["capacity"]["v1"]["8"]), {"quiet": [], "busy": []}
    cfg = (ROOT / "interference").resolve()
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "haproxy.cfg").write_text("defaults\n  mode http\n  timeout connect 2s\n  timeout client 30s\n  timeout server 30s\n"
                                     "frontend f\n  bind :8080\n  http-request return status 200\n")
    cpus = os.environ.get("LOAD_CPUS", "10-13")
    for i in (1, 2, 3):
        for kind in seen:
            try:
                if kind == "busy":
                    sh("docker", "run", "-d", "--rm", "--name", "pilot-dummy", "--network", "k3d-pilot", "--cpuset-cpus", cpus,
                       "-v", f"{cfg}/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro", "haproxy:2.8")
                    sh("docker", "run", "-d", "--rm", "--name", "pilot-noise", "--network", "k3d-pilot", "--cpuset-cpus", cpus,
                       "-v", f"{Path('load.js').resolve()}:/load.js:ro", "grafana/k6:2.4.0", "run", "--quiet", "--no-usage-report",
                       "-e", "SITUATION=history", "-e", f"PEAK={state['peak']}", "-e", "URL=http://pilot-dummy:8080", "-e", "OUT=/tmp", "/load.js")
                out = run(ROOT / f"interference/{kind}-{i}", "flat", "fixed", 1, rate, REPLICAS=8, IDLE=20)
            finally:
                subprocess.run(["docker", "rm", "-f", "pilot-noise", "pilot-dummy"], capture_output=True, check=False)
            seen[kind].append((k6(out)[0], cpu_per_request(out)))
    change = [st.median(x[j] for x in seen["busy"]) / st.median(x[j] for x in seen["quiet"]) - 1 for j in (0, 1)]
    state["interference"] = {**seen, "change_p95": change[0], "change_cpu_per_request": change[1]}
    save(state)
    say(f"INTERFERENCE: p95 {change[0]:+.1%}, CPU per request {change[1]:+.1%}")
    check_interference(state)


def check_interference(state):
    """Also runs on a restart, so a failed check can't be skipped by accident. Going ahead after a failure needs an "accepted" entry
    in prep.json saying who decided, when and why. It is committed with the settings and must be reported."""
    result = state["interference"]
    if max(abs(result["change_p95"]), abs(result["change_cpu_per_request"])) <= 0.05:
        return
    if not result.get("accepted"):
        raise SystemExit("STOPPED: the load generator affects the app by more than 5%")
    say(f"INTERFERENCE failed its limit; going ahead: {result['accepted']}")


def noise(state, numbers):
    for i in numbers:
        out = run(ROOT / f"noise/{i}", "launch", "fixed", 1, state["peak"], REPLICAS=8)
        state.setdefault("noise", {})[str(i)] = [k6(out)[0], cpu_per_request(out)]
        save(state)
    if len(state["noise"]) > 1:
        p95, cpu = (spread([v[j] for v in state["noise"].values()]) for j in (0, 1))
        say(f"NOISE over {len(state['noise'])} runs: p95 spread {p95:.1%}, CPU per request spread {cpu:.1%}")
        if max(p95, cpu) > 0.10:
            raise SystemExit("STOPPED: identical runs differ by more than 10%")


def edit(path, pattern, value):
    text = Path(path).read_text()
    new, n = re.subn(pattern, lambda m: m[1] + str(value), text, flags=re.M)
    if n != 1:
        raise SystemExit(f"STOPPED: no single match for {pattern} in {path}")
    Path(path).write_text(new)


def settings(state):
    one_pod = state["capacity"]["v1"]["1"]
    return {"hpa_cpu": (r"(averageUtilization: )\d+", "scaler.yaml", [60, 70, 80]),
            "hpa_rate": (r'(threshold: ")\d+', "scaler.yaml", [round(one_pod * s) for s in (0.65, 0.75, 0.85)]),
            "prophet": (r"(^HORIZON=)\d+", "settings.env", [15, 25, 35]),
            "ours": (r"(^FILL=)[\d.]+", "settings.env", [0.65, 0.75, 0.85]),
            "reactive_costs": (r"(^FILL=)[\d.]+", "settings.env", [0.65, 0.75, 0.85])}


def ideal_cpu(out, cap, version="v1"):
    """Core-seconds if the pod count were always the smallest that carries the planned rate on this version."""
    knots = json.loads((out / "knots.json").read_text())
    return sum(next((n for n in range(1, 13) if not judge.is_short(judge.line(knots, t), {version: n}, cap)), 12)
               * judge.POD_CORES for t in range(judge.WINDOW))


def choose(tried):
    """tried: [(setting, seconds short, CPU used / ideal CPU)]. The protocol's tuning rule."""
    fits = [t for t in tried if t[2] <= MAX_EXTRA_CPU]
    if not fits:
        return min(tried, key=lambda t: t[2])[0]
    least = min(t[1] for t in fits)
    return min((t for t in fits if t[1] <= least + TIE_SECONDS), key=lambda t: t[2])[0]


def tune(state):
    cap = judge_capacity(state)
    table = settings(state)
    jobs = [(a, v, s) for s in TUNING_SEEDS for i in range(3) for a in ARMS for v in [table[a][2][i]]]
    random.Random(1).shuffle(jobs)
    scores = {}
    for arm, value, seed in jobs:
        pattern, file, _ = table[arm]
        edit(f"autoscalers/{arm}/{file}", pattern, value)
        out = run(f"tuning/{arm}-{value}", "launch", arm, seed, state["peak"], rest=30)
        short, cpu = judge.score(out, cap)
        scores.setdefault(arm, {}).setdefault(str(value), []).append([short, cpu / ideal_cpu(out, cap)])
    state["tuning"], state["chosen"] = scores, {}
    for arm, by_value in scores.items():
        tried = [(v, st.mean(x[0] for x in r), st.mean(x[1] for x in r)) for v, r in by_value.items()]
        state["chosen"][arm] = choose(tried)
        edit(f"autoscalers/{arm}/{table[arm][1]}", table[arm][0], state["chosen"][arm])
        say(f"TUNED {arm}: {state['chosen'][arm]} from {tried}")
    save(state)


def judge_capacity(state):
    return {v: sorted([int(n), r] for n, r in c.items()) for v, c in state["capacity"].items()}


def freeze(state):
    """Write the run order and commit every setting before the first pilot run."""
    rng, order = random.Random(20261226), []
    for seed in SEEDS:
        block = [[sit, arm, seed] for sit in SITUATIONS for arm in ARMS]
        rng.shuffle(block)
        order += block
    state["order"] = order
    save(state)
    Path("runs").mkdir(exist_ok=True)
    Path("runs/capacity.json").write_text(json.dumps(judge_capacity(state)))
    sh("git", "add", "app/app_v2.py", "autoscalers", "costs", "history/v1-cpu.csv", "prep.json", "runs/capacity.json")
    sh("git", "commit", "-m", "Freeze the pilot's tuned settings, costs, load and run order\n\nMade by campaign.py before the first pilot run.")
    state["frozen"] = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    save(state)
    say(f"FROZEN at {state['frozen']}")


def main():
    state = load_state()
    if "overload" not in state:
        out = run("overload", "flat", "fixed", 1, 1300, REPLICAS=1)      # stops here if k6 itself drops requests
        state["overload"] = k6(out)
        save(state)
    for pods in PODS["v1"]:
        capacity(state, "v1", pods)
    state["peak"] = round(3.7 * state["capacity"]["v1"]["4"] / 4)
    save(state)
    say(f"PEAK {state['peak']}/s")
    if "rules" not in state:
        set_rules(state)
    for pods in PODS["v2"]:
        capacity(state, "v2", pods)
    subprocess.run(["kubectl", "delete", "namespace", "pilot", "--ignore-not-found", "--wait"], check=True)
    for version in ("v1", "v2"):
        if not Path(f"costs/{version}.json").exists():
            sh(os.environ.get("COST_PYTHON", sys.executable), "controllers/measure_costs.py", version, env=cost_env())
    interference(state)
    if not Path("history/v1-cpu.csv").exists():
        out = run("history", "history", "record_history", 103, state["peak"])
        shutil.copy(out / "v1-cpu.csv", "history/v1-cpu.csv")
    noise(state, [1, 2])
    if "chosen" not in state:
        tune(state)
    noise(state, [3, 4])
    if "frozen" not in state:
        freeze(state)
    for n, (sit, arm, seed) in enumerate(state["order"]):
        run("runs", sit, arm, seed, state["peak"], rest=120)
        say(f"PILOT {n + 1} of {len(state['order'])} done")
    noise(state, [5, 6])
    say("ALL RUNS DONE. Next: python3 judge.py runs")


if __name__ == "__main__":
    main()
