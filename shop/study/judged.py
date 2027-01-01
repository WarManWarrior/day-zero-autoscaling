"""The judged runs of the newest method on the shop. Design, traffic rule and success rule: docs/JUDGED_SHOP.md, fixed before any of them.

  python3 judged.py traffic FOLDER                          makes patterns 11 to 15 from the unpacked Azure Functions trace of 2019 (once)
  python3 judged.py run [--until 2027-01-02T09:00+05:30]    one run after another; with --until, starts none that can't end by then
  python3 judged.py stop                                    from another window: end after the current run. `run` goes on from there
  python3 judged.py judge                                   the verdict, only when every run is done
Safe to interrupt: a run cut short is repeated, finished ones never are.
"""
import argparse
import csv
import fcntl
import json
import math
import statistics as st
import sys
from datetime import datetime
from pathlib import Path

import tune
from tune import study

sys.path.insert(0, str(study.KIT))
import traces  # noqa: E402

ARMS = {"seeded": [2.5], "seeded_alone": [3.5], "hpa_rate": [0.85], "hpa_cpu": [0.50], "prophet": [0.50], "hpa_rate_topup": [0.85]}      # chosen in the trials
COMPETITORS = "hpa_rate", "hpa_cpu", "prophet"          # what people can use today
PATTERNS, ROUNDS = [11, 12, 13, 14, 15], [study.HERE / f"judged/round-{n}" for n in (1, 2, 3)]
DAYS, MINUTES, WITH_CALLS = 14, 10, 5
MIN_CUT, MIN_SECONDS, MAX_CPU, MIN_WINS = 0.30, 10, 1.10, 3


def launches(days):
    """days: for each day, rows of (owner, app, [calls in each minute]). Returns [(app, first minute, calls a minute)], by the rule in the plan."""
    calls, owner, day = {}, {}, 0
    for day, rows in enumerate(days):
        for who, app, counts in rows:
            owner[app] = who
            mine = calls.setdefault(app, {})
            for m, n in enumerate(counts):
                if n:
                    mine[1440 * day + m] = mine.get(1440 * day + m, 0) + n
    end, found = 1440 * (day + 1), []
    for app, mine in calls.items():
        first = min(mine, default=0)
        if first < 1440 or first + MINUTES > end:       # already there on the first day, or cut off by the end of the trace
            continue
        shape = [mine.get(first + m, 0) for m in range(MINUTES)]
        if sum(n > 0 for n in shape) >= WITH_CALLS:
            found.append((app, first, shape))
    best = {}
    for row in sorted(found, key=lambda r: (-sum(r[2]), r[0])):
        best.setdefault(owner[row[0]], row)             # one app for each owner: their apps can be copies of one another
    return list(best.values())


def web_calls(path):
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["Trigger"] == "http":
                yield r["HashOwner"], r["HashApp"], [int(r[str(m)]) for m in range(1, 1441)]


def traffic(place):
    chosen = launches(web_calls(place / f"invocations_per_function_md.anon.d{d:02d}.csv") for d in range(1, DAYS + 1))
    print(f"{len(chosen)} new apps; the first {len(PATTERNS)} are used")
    save(zip(PATTERNS, chosen))


def save(rows):
    for p, (app, first, shape) in rows:
        out = study.HERE / f"patterns/launch-{p}.json"
        out.write_text(json.dumps({"trace": "Azure Functions 2019", "app": app[:8], "first_call_minute": first, "calls_per_minute": shape,
                                   "knots": traces.knots(shape, study.USERS, 60)}) + "\n")
        print(p, app[:8], first, shape)


def jobs(n):
    return tune.added_jobs(ARMS, 20270201 + n, PATTERNS)


def run(until):
    """One full round after another, so that stopping early leaves every autoscaler with the same runs."""
    if not study.SLOWDOWN.exists():
        raise SystemExit("run capacity.py first: the method needs to know how much pods slow down")
    for n, tune.TRIALS in enumerate(ROUNDS):
        tune.TRIALS.mkdir(parents=True, exist_ok=True)
        for job in jobs(n):
            if not tune.do(job, until):
                study.say("STOPPED before the next run; `run` goes on from here")
                return False
            if not (tune.folder(job) / "done").exists():
                raise SystemExit(f"STOPPED: {tune.folder(job).name} failed twice. Find out why before going on")
    study.say("ALL JUDGED RUNS DONE")
    return True


def decide(data):
    """data: {autoscaler: {pattern: [(poor seconds, core-seconds) of each run]}}. Returns (means, best competitor, {other: how ours compares})."""
    each = {a: {p: st.mean(r[0] for r in runs) for p, runs in by.items()} for a, by in data.items()}
    mean = {a: (st.mean(each[a].values()), st.mean(st.mean(r[1] for r in runs) for runs in by.values())) for a, by in data.items()}
    best = min(COMPETITORS, key=lambda a: mean[a])

    def against(other):
        ours, theirs = mean["seeded"], mean[other]
        pairs = [(each["seeded"][p], each[other][p]) for p in each[other]]
        wins, both_fine = sum(a < b for a, b in pairs), sum(a == b == 0 for a, b in pairs)
        cut, saved, cpu = 1 - ours[0] / theirs[0] if theirs[0] else 0, theirs[0] - ours[0], ours[1] / theirs[1]
        met = (cut >= MIN_CUT - 1e-9 and saved >= MIN_SECONDS - 1e-9 and cpu <= MAX_CPU + 1e-9
               and wins >= MIN_WINS and wins + both_fine == len(pairs))
        return {"less_poor": cut, "seconds_saved": saved, "cpu": cpu, "wins": wins, "neither_poor": both_fine, "met": met}
    return mean, best, {a: against(a) for a in data if a != "seeded"}


def judge():
    data, left = {}, 0
    for n, place in enumerate(ROUNDS):
        for arm, value, p in jobs(n):
            out = place / f"{arm}-{value:.2f}-pattern-{p}"
            if (out / "done").exists():
                data.setdefault(arm, {}).setdefault(p, []).append(study.score(out))
            else:
                left += 1
    if left:
        raise SystemExit(f"{left} runs are still to be done; no comparison before then")
    mean, best, found = decide(data)
    alone = decide({**{a: data[a] for a in COMPETITORS}, "seeded": data["seeded_alone"]})[2][best]
    lines = [f"{a:15s} {poor:6.1f} s poor {cpu:7.0f} core-s   " + "  ".join(f"{p}: {[r[0] for r in runs]}" for p, runs in sorted(data[a].items()))
             for a, (poor, cpu) in sorted(mean.items(), key=lambda x: x[1])]
    lines += [f"against {a}: {json.dumps({k: round(v, 3) for k, v in d.items()})}" for a, d in found.items()]
    lines += [f"VERDICT, against the best competitor ({best}): {'PASS' if found[best]['met'] else 'FAIL'}",
              f"Our autoscaler adds something beyond the CPU top-up (against hpa_rate_topup): {'YES' if found['hpa_rate_topup']['met'] else 'NOT SHOWN'}",
              f"Our method without the top-up, against {best}: {'MEETS THE RULE' if alone['met'] else 'DOES NOT MEET THE RULE'} {json.dumps({k: round(v, 3) for k, v in alone.items()})}"]
    print("\n".join(lines))
    (study.HERE / "judged/verdict.txt").write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["traffic", "run", "stop", "judge"])
    ap.add_argument("folder", nargs="?", type=Path)
    ap.add_argument("--until", type=datetime.fromisoformat)
    a = ap.parse_args()
    tune.STOP = study.HERE / "judged/STOP"
    if a.what == "traffic":
        traffic(a.folder)
    elif a.what == "judge":
        judge()
    elif a.what == "stop":
        tune.STOP.touch()
    else:
        if a.until and not a.until.tzinfo:
            ap.error("--until needs its time zone")
        with open("/tmp/pilot-run.lock", "w") as lock:  # shared with every other runner: never two runs at once
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            tune.STOP.parent.mkdir(parents=True, exist_ok=True)
            tune.STOP.unlink(missing_ok=True)
            raise SystemExit(0 if run(a.until.timestamp() if a.until else math.inf) else 3)


if __name__ == "__main__":
    main()
