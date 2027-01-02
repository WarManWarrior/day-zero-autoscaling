"""Trial runs on the shop that choose every autoscaler's setting. The plan and the rule are in docs/TRIALS.md. Trials are never results.

  python3 tune.py list                                      the runs in order, and which are done
  python3 tune.py run [--until 2026-12-31T09:00+05:30]      one run after another; with --until, starts none that can't end by then
  python3 tune.py stop                                      from another window: end after the current run. `run` goes on from there later
  python3 tune.py report                                    table and choice from the runs so far; writes trials/tuning/summary.csv
Safe to interrupt: a run cut short is repeated, finished ones never are. Same needs as shop_study.py.
"""
import argparse
import csv
import fcntl
import json
import math
import random
import shutil
import statistics as st
import subprocess
import time
from datetime import datetime

import shop_study as study
from shop_study import HERE, say

PATTERNS = [6, 7]                                       # the first two apps' patterns after the five that were judged
GRID = {"steady": [0.75, 0.85, 0.95], "steady_reactive": [0.75, 0.85, 0.95], "hpa_rate": [0.65, 0.75, 0.85], "hpa_cpu": [0.60, 0.70, 0.80],
        "prophet": [0.60, 0.70, 0.80]}
ADDED = {"relief": GRID["steady"], "relief_reactive": GRID["steady"]}         # changed after the first six trials: `run --added`, docs/TRIALS.md
PLAN = {"seeded": [2.0], "hpa_rate_topup": [0.85], "hpa_rate": [0.85]}       # twice each: `run --plan`, docs/PRACTICE_RUNS.md. For `seeded`, the setting
PLAN_ROUNDS = [HERE / f"trials/seeded-{n}" for n in (1, 2)]     # is how many times its average miss the forecast keeps free
BESIDE = {"seeded": [2.0], "prophet": [0.50], "hpa_rate": [0.85]}            # `run --beside-prophet`, docs/PRACTICE_PROPHET.md, twice each on new patterns
BESIDE_PATTERNS, BESIDE_ROUNDS = [8, 9], [HERE / f"trials/prophet-{n}" for n in (1, 2)]
AGAIN = {"seeded": [2.5], "prophet": [0.50], "hpa_rate": [0.85]}             # `run --again`, docs/PRACTICE_AGAIN.md: the method as changed on 1 January
AGAIN_PATTERNS, AGAIN_ROUNDS = [16, 17], [HERE / f"trials/again-{n}" for n in (1, 2)]
ON_TIME = {"on_time": [1.0, 1.2], "hpa_rate": [0.50, 0.65], "hpa_cpu": [0.40], "prophet": [0.40]}      # `run --on-time`, docs/OWN_PART.md, once each on AGAIN_PATTERNS
ON_TIME_ROUNDS = [HERE / "trials/on-time-1"]
REFERENCE = ("ours", 0.75)                              # the method before the CPU fix, exactly as judged. Shown, never tuned
MAX_CPU, TIE = 1.35, 5                                  # the pilot's tuning rule (campaign.choose)
RUN_SECONDS = 15 * 60                                   # a run takes about 13 minutes
TRIALS = HERE / "trials/tuning"
STOP = TRIALS / "STOP"


def first_jobs():
    return added_jobs({**GRID, REFERENCE[0]: [REFERENCE[1]]}, 20261230)


def added_jobs(grid=ADDED, seed=20261231, patterns=PATTERNS):
    rng, jobs = random.Random(seed), []
    for p in patterns:
        block = [(a, v, p) for a, values in grid.items() for v in values]
        rng.shuffle(block)
        jobs += block
    return jobs


def plan_jobs(n):
    return added_jobs(PLAN, 20270101 + n)


def folder(job):
    arm, value, pattern = job
    return TRIALS / f"{arm}-{value:.2f}-pattern-{pattern}"


def ideal(costs, knots):
    """Core-seconds if every service always had the fewest pods that carry the users of that second, by the measured costs."""
    top, total = max(r for _, r in knots), 0
    for c in costs.values():
        peak = study.USERS / 3 * sum(x * c["cpu_seconds"][study.manifests.backend("storefront", p)] for p, x in study.path_shares().items()) / c["pod_cores"]
        total += c["pod_cores"] * sum(max(1, math.ceil(peak * study.judge.line(knots, t) / top - 1e-9)) for t in range(study.WINDOW))
    return total


def scores(where=None):
    """{(autoscaler, setting): {pattern: (poor seconds, core-seconds, times the ideal CPU)}} of the runs that are done."""
    out = {}
    for path in sorted((where or TRIALS).glob("*/done")):
        run = path.parent
        job = json.loads(path.read_text())
        poor, cpu = study.score(run)
        least = ideal(json.loads((run / "costs.json").read_text()), json.loads((run / "pattern.json").read_text())["knots"])
        out.setdefault((job[0], job[1]), {})[job[2]] = (poor, cpu, cpu / least)
    return out


def choose(found, arm):
    """The setting the rule picks, or None while one that was planned has no valid run on some pattern."""
    tried = {v: r for (a, v), r in found.items() if a == arm and set(r) == set(PATTERNS)}
    if not set({**ADDED, **PLAN, **GRID}[arm]) <= set(tried):
        return None
    mean = {v: [st.mean(x[i] for x in r.values()) for i in range(3)] for v, r in tried.items()}
    fits = [v for v in mean if mean[v][2] <= MAX_CPU]
    if not fits:
        return min(mean, key=lambda v: mean[v][2])
    least = min(mean[v][0] for v in fits)
    return min((v for v in fits if mean[v][0] <= least + TIE), key=lambda v: mean[v][2])


def beyond(found, arm):
    """One more setting, 0.10 further, if the choice is the lowest or highest tried. Never above 0.95. Once for each autoscaler."""
    best, low, high = choose(found, arm), min(GRID[arm]), max(GRID[arm])
    more = {low: round(low - 0.10, 2), high: round(high + 0.10, 2)}.get(best)
    return more if more and more <= 0.95 else None


def extra_jobs():
    path = TRIALS / "extra.json"
    if not path.exists():
        found = scores()
        path.write_text(json.dumps([(a, v, p) for a in GRID if (v := beyond(found, a)) for p in PATTERNS]))
    return [tuple(j) for j in json.loads(path.read_text())]


def do(job, until):
    """True once the job is settled: done, or failed twice since this program started. False when asked to stop, or when there is no time left for it."""
    out, failed = folder(job), 0
    while not (out / "done").exists():
        if failed >= 2:
            say(f"skipped {out.name}: it failed twice")
            return True
        if STOP.exists() or time.time() + RUN_SECONDS > until:
            return False
        if out.exists():                                # cut short by a restart
            put_away(out, "stopped")
        say(f"{job[0]} at {job[1]:.2f}, pattern {job[2]}")
        try:
            study.one_run(out, job[0], job[2], job[1])
        except (subprocess.SubprocessError, OSError, TypeError, ValueError) as e:
            (out / "INVALID").write_text(f"{type(e).__name__}: {e}\n{getattr(e, 'stderr', '')}")
        if (out / "INVALID").exists():
            say((out / "INVALID").read_text().strip())
            put_away(out, "INVALID")
            failed += 1
        else:
            (out / "done").write_text(json.dumps(job))
            say(f"   {study.score(out)[0]} s poor, {study.score(out)[1]:.0f} core-s")
        time.sleep(30)
    return True


def put_away(out, why):
    keep = TRIALS / "discarded" / f"{int(time.time())}-{out.name}-{why}"
    keep.parent.mkdir(exist_ok=True)
    shutil.move(out, keep)


def again_jobs(n):
    return added_jobs(AGAIN, 20270105 + n, AGAIN_PATTERNS)


def on_time_jobs(n):
    return added_jobs(ON_TIME, 20270107 + n, AGAIN_PATTERNS)


def beside_jobs(n):
    return added_jobs(BESIDE, 20270103 + n, BESIDE_PATTERNS)


def run_plan(until, rounds=None, jobs=plan_jobs):
    """Every run once, then every run again: one run says little (the repeats of 31 December)."""
    global TRIALS
    rounds = rounds or PLAN_ROUNDS
    if not study.SLOWDOWN.exists():
        raise SystemExit("run capacity.py first: the method needs to know how much pods slow down (docs/PRACTICE_RUNS.md)")
    for n, TRIALS in enumerate(rounds):
        if not run(until, jobs(n)):
            return False
        missing = [folder(j).name for j in jobs(n) if not (folder(j) / "done").exists()]
        if missing:         # a mean of fewer runs, or of other patterns, would not be comparable
            raise SystemExit(f"STOPPED, NO MEANS: failed twice in {TRIALS.name}: {', '.join(missing)}. Find out why, then start again")
    both = [scores(d) for d in rounds]
    print("MEANS OF BOTH ROUNDS, TRIALS AND NOT RESULTS")
    for a, v in both[0]:
        runs = [x for b in both for x in b.get((a, v), {}).values()]
        poor, cpu, times = (st.mean(x[i] for x in runs) for i in range(3))
        print(f"{a:16s} {v:7.2f} {poor:8.1f} {cpu:8.0f} {times:9.2f}   {len(runs)} runs, poor {[x[0] for x in runs]}")
    if jobs is on_time_jobs:
        print(on_time_choice(both[0], [scores(d) for d in AGAIN_ROUNDS]))
    if jobs is again_jobs:
        print(again_mark(both))
        for a, v in both[0]:
            print(f"poor sign-in seconds, {a}: {[study.BIN * sum(study.poor_seconds(d / f'{a}-{v:.2f}-pattern-{p}', ['login'])) for d in rounds for p in AGAIN_PATTERNS]}")
    return True


def on_time_choice(new, earlier):
    """Whether test A in docs/OWN_PART.md goes on, and with which settings. new: scores() of the practice. earlier: of the runs of 1 January on the same patterns."""
    runs = {}
    for found in (new, *earlier):
        for (a, v), by in found.items():
            if a in ON_TIME:
                runs.setdefault(a, {}).setdefault(v, []).extend(x[:2] for x in by.values())
    mean = {a: {v: tuple(st.mean(x[i] for x in xs) for i in (0, 1)) for v, xs in by.items()} for a, by in runs.items()}
    for v in (1.2, 1.0):
        poor, cpu = mean["on_time"][v]
        chosen = {}
        for a in ("hpa_rate", "hpa_cpu", "prophet"):
            fair = {x: m for x, m in mean[a].items() if m[1] <= cpu}
            chosen[a] = min(fair, key=lambda x: fair[x]) if fair else min(mean[a], key=lambda x: mean[a][x][1])
        others = [mean[a][x] for a, x in chosen.items()]
        if all(p - poor >= 10 - 1e-9 and poor <= 0.7 * p + 1e-9 and cpu <= 1.1 * c + 1e-9 for p, c in others):
            return f"GO ON with on_time at {v} against {chosen}"
    return "DON'T GO ON: neither setting meets the mark"


def again_mark(both):
    """The pass mark in docs/PRACTICE_AGAIN.md. both: scores() of each round."""
    mean = {a: [st.mean(x[i] for b in both for x in b[a, v[0]].values()) for i in (0, 1)] for a, v in AGAIN.items()}
    (poor, cpu), others = mean.pop("seeded"), mean
    service = all(p - poor >= 10 - 1e-9 and poor <= 0.7 * p + 1e-9 for p, _ in others.values()) and min(p for p, _ in others.values()) >= 15
    cheap = all(cpu <= 1.1 * c + 1e-9 for _, c in others.values())
    return "MARK " + ("MET" if service and cheap else "MISSED on CPU alone" if service else "MISSED")


def run(until, added=None):
    TRIALS.mkdir(parents=True, exist_ok=True)
    settled = (all(do(j, until) for j in added) if added else
               all(do(j, until) for j in first_jobs()) and all(do(j, until) for j in extra_jobs()))
    say("ALL TRIALS SETTLED" if settled else "STOPPED before the next run; `run` goes on from here")
    study.sh("docker", "rm", "-f", "pilot-scaler", "pilot-k6", check=False)
    report()
    return settled


def report():
    found = scores()
    with (TRIALS / "summary.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["autoscaler", "setting", "pattern", "poor_seconds", "cpu_core_seconds", "times_ideal_cpu"])
        out.writerows([a, v, p, r[0], round(r[1]), round(r[2], 3)] for (a, v), by in sorted(found.items()) for p, r in sorted(by.items()))
    print("TRIAL RUNS, NOT RESULTS\nautoscaler       setting   poor s   core-s   x ideal   patterns")
    for (a, v), by in sorted(found.items()):
        poor, cpu, times = (st.mean(r[i] for r in by.values()) for i in range(3))
        print(f"{a:16s} {v:7.2f} {poor:8.1f} {cpu:8.0f} {times:9.2f}   {sorted(by)}")
    for a in [*GRID, *(x for x in {**ADDED, **PLAN} if any(k[0] == x for k in found))] if TRIALS.name == "tuning" else []:
        print(f"{a}: {choose(found, a) or 'not all of its runs are done'}")


def alone(ap, until, work):
    """Do work(until) with no other run going on. Ends the program: 0 when all is done, 3 when stopped with more to do."""
    if until and not until.tzinfo:
        ap.error("--until needs its time zone")
    with open("/tmp/pilot-run.lock", "w") as lock:      # shared with every other runner
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        STOP.parent.mkdir(parents=True, exist_ok=True)
        STOP.unlink(missing_ok=True)                    # here and not in each round, or a stop asked for between rounds would be lost
        raise SystemExit(0 if work(until.timestamp() if until else math.inf) else 3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["list", "run", "stop", "report"])
    ap.add_argument("--until", type=datetime.fromisoformat, help="with the time zone, for example 2026-12-31T07:15+05:30")
    ap.add_argument("--added", action="store_true", help="the runs added later (docs/TRIALS.md), not the first plan's")
    ap.add_argument("--plan", action="store_true", help="the practice runs in docs/PRACTICE_RUNS.md")
    ap.add_argument("--again", action="store_true", help="the practice runs in docs/PRACTICE_AGAIN.md")
    ap.add_argument("--on-time", action="store_true", help="the practice session in docs/OWN_PART.md")
    ap.add_argument("--beside-prophet", action="store_true", help="the practice runs in docs/PRACTICE_PROPHET.md")
    a = ap.parse_args()
    if a.what == "run":
        alone(ap, a.until, run_plan if a.plan else lambda until: run_plan(until, BESIDE_ROUNDS, beside_jobs) if a.beside_prophet else
              run_plan(until, AGAIN_ROUNDS, again_jobs) if a.again else run_plan(until, ON_TIME_ROUNDS, on_time_jobs) if a.on_time else run(until, added_jobs() if a.added else None))
    elif a.what == "stop":
        STOP.touch()
    elif a.what == "report":
        report()
    else:
        for n, j in enumerate(first_jobs() + added_jobs(), 1):
            print(n, folder(j).name, "done" if (folder(j) / "done").exists() else "")


if __name__ == "__main__":
    main()
