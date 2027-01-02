"""SIMULATION, not evidence. Where could a test show what our own part adds beyond the borrowed CPU top-up? For docs/OWN_PART.md.

  python3 simulation/own_part.py        traffic used before (launches.json); real applications by their measured costs
Kubernetes by request rate gets the same top-up, with and without our launch pods. The user numbers are right for everyone.
"""
import json
import math
import random
import statistics as st
from dataclasses import replace
from multiprocessing import Pool

import improve
import simulate as s
from day_zero import DayZeroPolicy, ReplicaLimits, TopUp

MAX = s.MAX_PODS = improve.MAX = 20
# Draft mixes of second-app/load.js, and one for the opening of ticket sales: most people log in, search and book. All three are our own guesses.
TICKETS = {"searches": dict(stations=13, search=32, search_other=14, contacts=10, insurance=6, food=5, orders=15, login=3, book=2),
           "sale opens": dict(stations=10, search=30, search_other=10, contacts=10, insurance=5, food=0, orders=12, login=13, book=10)}
OURS = {**improve.N, "times": 2.5}
ARMS = ("ours", "ours, one launch pod", "rate at 0.85", *(f"rate, top-up at {f}" for f in (0.65, 0.75, 0.85)), *(f"rate, top-up, launch pods at {f}" for f in (0.65, 0.75, 0.85)))
# application, users, pod size compared with today's, start-up time compared with today's
LIGHT = "storefront", "catalog", "recommendations"          # a request here takes milliseconds, so a small pod still answers quickly
CASES = [("shop", 600, 1, 1), ("shop, small light services", 600, 0.2, 1), ("shop, small light services", 600, 0.2, 1.5), ("shop, small light services", 600, 0.2, 3), ("searches", 600, 1, 1), ("sale opens", 300, 1, 1), ("sale opens", 300, 0.5, 2), ("sale opens", 600, 1, 1)]


def application(name, users, size, boot):
    """({action: requests/s at the busiest moment}, {service: costs})"""
    if name.startswith("shop"):
        raw = json.loads((s.SHOP / "trials/capacity/costs.json").read_text())
        peak = json.loads(next((s.SHOP / "trials/again-1").glob("seeded*16/peak.json")).read_text())
        peak = {r: v * users / 600 for r, v in peak.items()}
    else:
        raw, mix = json.loads((s.ROOT / "second-app/costs.json").read_text()), TICKETS[name]
        peak = {f"r_door_{a}": users / 3 * v / sum(mix.values()) for a, v in mix.items()}
    return peak, {n: s.RouteCosts({r: c["cpu_seconds"].get(r, 1e-9) for r in peak}, c["pod_cores"] * (size if "small" not in name or n in LIGHT else 1), boot * c["startup_seconds"], top_up=2.0) for n, c in raw.items()}


def launch_pods(c, peak):
    p = DayZeroPolicy.seeded(c, peak, limits=ReplicaLimits(n_max=MAX))
    return min(MAX, math.ceil(p.plan.pods({}, c.startup_seconds + 5, p.costs, MAX) - 1e-9))


def job(args):
    case, k, arm = args
    peak, services = application(*case)
    x, rng, total = json.loads((s.HERE / "launches.json").read_text())[k], random.Random(k), sum(peak.values())
    top = max(st.mean(x["bins"][max(0, i - 1):i + 2]) for i in range(120))
    series = [(float(t), dict.fromkeys(peak, 0.0)) for t in range(-60, 1, 5)] + [
        (5.0 * (i + 1), {a: s.poisson(rng, v * n / top * 5) / 5 for a, v in peak.items()}) for i, n in enumerate(x["bins"])]
    cpu = late = most = 0
    extra = {}
    for c in services.values():
        watch, least = {"real": False, "use": 0.0, "size": 1.0, "settled": False}, launch_pods(c, peak)
        if arm.startswith("ours"):
            decide, size = improve.policy(OURS, c, peak, 0.0, watch, random.Random(k), [0.0, lambda t: 0.0])
            if "one" in arm:            # everything of ours, but it starts with one pod until the first user comes
                inner, seen = decide, []

                def decide(t, r, n, inner=inner, seen=seen):
                    pods = inner(t, r, n)
                    seen += [1] if any(r.values()) else []
                    return pods if seen else 1
        else:
            rate, t_up = s.on_rate(c, float(arm[-4:])), TopUp(hurry=0.5)
            floor = least if "launch" in arm else 1
            decide = lambda t, r, n, rate=rate, floor=floor: max(floor, rate(t, r, n))         # noqa: E731
            size = (lambda t, r, w, n, c=c, t_up=t_up: t_up.size(t, c.demand(r), w, n, c)) if "top-up" in arm else None

        def counted(t, r, n, decide=decide):
            pods = decide(t, r, n)
            extra[t] = extra.get(t, 0) + pods - 1
            return pods
        a, b = s.run(series, c, counted, c.startup_seconds + 1, c.patience, watch=watch, top_up=size, think=3.0)
        cpu, late = cpu + a, late + b
    return cpu, late, max(extra.values())


def main():
    picks = range(0, 70, 4)
    jobs = [(c, k, a) for c in CASES for a in ARMS for k in picks]
    with Pool() as pool:
        got = dict(zip(jobs, pool.map(job, jobs, chunksize=4)))
    for case in CASES:
        peak, services = application(*case)
        pods = {n: launch_pods(c, peak) for n, c in services.items()}
        cores = sum(c.demand(peak) for c in services.values())
        print(f"\n{case[0]}, {case[1]} users, pods of {case[2]} x today's size, start-up x {case[3]}: {cores:.1f} cores at the busiest moment; more than one launch pod: "
              f"{ {n: p for n, p in pods.items() if p > 1} or 'nowhere'}")
        for a in ARMS:
            rows = [got[case, k, a] for k in picks]
            print(f"  {a:35s} late {st.mean(r[1] for r in rows):6.1f} s   CPU {st.mean(r[0] for r in rows):6.0f}   most extra pods: median {st.median(r[2] for r in rows):.0f}, largest {max(r[2] for r in rows)}"
                  + ("" if a == "ours" else f"   ours less late on {sum(o[1] < r[1] - 1e-9 for o, r in zip((got[case, k, 'ours'] for k in picks), rows))}, level on {sum(abs(o[1] - r[1]) < 1e-9 for o, r in zip((got[case, k, 'ours'] for k in picks), rows))} of {len(rows)}"))


if __name__ == "__main__":
    main()
