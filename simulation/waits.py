"""SIMULATION, not evidence. Single requests in the shop and in made-up applications, to test pods planned by waiting (docs/NEW_IDEAS.md). No extra CPU for running pods.

  python3 simulation/waits.py check           against the shop's practice runs on the cluster
  python3 simulation/waits.py try [step]      on launches used before (launches.json), to choose settings
  python3 simulation/waits.py tickets         Train Ticket with its measured costs, for docs/OWN_PART.md: poor service, CPU and the most pods at once
  python3 simulation/waits.py traffic FOLDER  makes waits.json: places 86 to 155 of the 2019 trace's ranking, which nothing has used
  python3 simulation/waits.py test            once, on waits.json

A pod works on one request at a time. New requests go to the pod with the fewest. A pod takes its start-up time and 4 s more until requests reach it, and gets 30% less done while
requests wait over a second in it. Kubernetes looks every 15 s, as it does by default. An action visits its services independently and its time is their sum.
"""
import json
import math
import random
import statistics as st
import sys
import zlib
from collections import deque
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / x) for x in ("simulation", "shop/study", "shop", "pilot", "pilot/controllers")]
import simulate as s  # noqa: E402
from day_zero import CostLearner, DayZeroPolicy, Misses, ReplicaLimits, RouteCosts, Waits  # noqa: E402

MAX, BINS = 20, 120
FACTOR = {"accounts": 0.96, "photos": 0.79, "reports": 0.51, "storefront": 0.77, "recommendations": 0.94}        # CPU really used / measured, from saved runs (clumps.py)
WORLDS = {"": {}, "requests cost 1.5 times as much": {"cost": 1.5}, "Kubernetes looks every 5 s": {"every": 5}, "pods picked at random": {"random": True}, "the mix of requests changes": {"mix": True}}


# --- applications and traffic
def shop():
    import shop_study as study
    raw, peak = json.loads(study.COSTS.read_text()), study.peak_rates()
    heavy = [r for r in peak if r.endswith(("photo", "report"))]
    services = {n: RouteCosts({r: c["cpu_seconds"][r] for r in peak}, c["pod_cores"], c["startup_seconds"]) for n, c in raw.items()}
    return peak, services, {r: 5.0 if r in heavy else 1.0 for r in peak}, {r: "login" if r.endswith("login") else "heavy" if r in heavy else "light" for r in peak}


def made_up(rng, boot):
    """Half the requests at twice the cost: the same pods, quicker to simulate."""
    share, services = s.application(rng)
    services = {f"s{i}": replace(c, cpu_seconds={r: 2 * c.cpu_seconds.get(r, 0.0) for r in share}, startup_seconds=float(boot), top_up=1.0) for i, c in enumerate(services)}
    accept = {r: max(1.0, 2.5 * max(c.cpu_seconds[r] / c.pod_cores for c in services.values())) for r in share}
    return {r: 100 * v for r, v in share.items()}, services, accept, {r: "heavy" if accept[r] > 1 else "light" for r in share}


def level(bins):
    """Share of the busiest moment in each 5 s."""
    smooth = [st.mean(bins[max(0, i - 1):i + 2]) for i in range(BINS)]
    return [x / max(smooth) for x in smooth]


def tickets(users=300):
    import own_part
    peak, services = own_part.application("sale opens", users, 1, 1)
    accept = {r: max(1.0, 2.5 * max(c.cpu_seconds[r] / c.pod_cores for c in services.values())) for r in peak}
    return peak, services, accept, {r: "heavy" if accept[r] > 1 else "light" for r in peak}


def arrivals(peak, levels, rng, mix=False):
    """mix: each kind of request becomes up to twice as common, or half as common, from the middle of the launch to its ends."""
    drift = {r: rng.uniform(-1, 1) if mix else 0.0 for r in peak}
    return sorted((5 * (i + rng.random()), r) for r, v in peak.items() for i, x in enumerate(levels) for _ in range(s.poisson(rng, 5 * v * x * 2 ** (drift[r] * (2 * i / BINS - 1)))))


# --- one service
def serve(asked, c, decide, rng, factor=1.0, world=None):
    """([seconds each request spent here], core-seconds set aside, pods every 5 s)"""
    world = world or {}
    pods, took, held, j, seen, log, used = [[-1e9, 0.0, deque()]], [0.0] * len(asked), 0.0, 0, {}, [], 0.0
    for t in range(-60, 5 * BINS, 5):
        rates = {**dict.fromkeys(c.cpu_seconds, 0.0), **{r: n / 5 for r, n in seen.items()}}
        n = max(1, min(MAX, decide(float(t), rates, len(pods), used, t - max(p[0] for p in pods) >= 15)))
        pods += [[t + c.startup_seconds + 1, t + c.startup_seconds + 1, deque()] for _ in range(n - len(pods))]
        gone = len(pods) - n
        if gone > 0:
            pods = sorted(pods, key=lambda p: p[0])[:n]
        log.append(n)
        if t >= 0:
            held += (5 * n + 4 * max(0, gone)) * c.pod_cores
        seen, used = {}, 0.0
        while j < len(asked) and asked[j][0] < t + 5:
            when, r = asked[j]
            x = c.cpu_seconds[r] * factor * world.get("cost", 1.0) / c.pod_cores
            seen[r] = seen.get(r, 0) + 1
            if x > 1e-6:
                open_ = [p for p in pods if p[0] + 3 <= when] or [min(pods, key=lambda p: p[0])]
                for p in open_:
                    while p[2] and p[2][0] <= when:
                        p[2].popleft()
                p = rng.choice(open_) if world.get("random") else min(open_, key=lambda p: (len(p[2]), rng.random()))
                start = max(p[1], when)
                if start - when > 20:           # the user has given up
                    took[j] = 20.0
                else:
                    x /= 0.7 if start - when > 1 else 1.0
                    p[1] = start + x
                    p[2].append(p[1])
                    took[j] = p[1] - when
                    used += x
            j += 1
        used = min(used / 5, len(pods)) * c.pod_cores           # cores in use, as Kubernetes' metrics would say
    return took, held, log


def poor(asked, took, accept, kind):
    """(poor seconds of 600, by kind) by the rule of the judged runs: over 5% and at least two of one kind's requests late in 5 s."""
    seen = {}
    for (t, r), x in zip(asked, took):
        n = seen.setdefault((int(t // 5), kind[r]), [0, 0])
        n[0] += 1
        n[1] += x > accept[r]
    bad = [(i, k) for (i, k), (n, late) in seen.items() if late >= 2 and late > 0.05 * n]
    return 5 * len({i for i, _ in bad}), {k: 5 * sum(x == k for _, x in bad) for k in set(kind.values())}


# --- autoscalers: (name, setting)
def kubernetes(c, by_cpu, share, every):
    limits, past = ReplicaLimits(n_max=MAX), []

    def decide(t, rates, n, used, _):
        past.append(used if by_cpu else c.demand(rates))
        return limits.settle(t, st.mean(past[-3:]) / (c.pod_cores * share), n) if t % every == 0 else n
    return decide


def ours(c, peak, accept, rng, waits, guess=1.0, alone=None):
    """guess: users expected / users who come. None: nobody knows. alone: the judged method without the top-up, with this much room."""
    limits, told = ReplicaLimits(n_max=MAX), {r: v * (guess or 1.0) for r, v in peak.items()}
    p = (DayZeroPolicy.seeded(c, told, top_up=False, misses=Misses(times=alone), limits=limits, learner=CostLearner(whole=True)) if alone else
         DayZeroPolicy.on_time(c, told, users_known=guess is not None, waits=replace(waits, accept=accept), limits=limits, learner=CostLearner(whole=True)))

    def decide(t, rates, n, used, settled):
        full = False
        if round(t) % 15 == 0 and settled:          # CPU readings come about every 15 s
            full = used > 0.95 * n * c.pod_cores
            if 0.1 * c.pod_cores < c.demand(rates) and not full:
                p.learner.learn(rates, used * rng.gauss(1, 0.05), n, p.costs)
        return p.decide(t, rates, n, drowning=full)["pods"]
    return decide


def scaler(arm, c, peak, accept, rng, every):
    name, x = arm
    if name in ("rate", "cpu"):
        return kubernetes(c, name == "cpu", x, every)
    if name == "fixed":             # pods for the busiest moment, filled to this share, and no autoscaler: needs the right number of users
        return lambda *_: math.ceil(c.demand(peak) / c.pod_cores / x - 1e-9)
    if name == "judged, no top-up":
        return ours(c, peak, accept, rng, None, alone=x)
    if name == "all requests equal":
        c = replace(c, cpu_seconds=dict.fromkeys(peak, c.demand(peak) / sum(peak.values())))
    waits = Waits(room=x, late=1.0) if name == "no waiting" else Waits(room=0.0, spread=(0.0,), busy_cost=x) if name == "no forecast" else Waits(busy_cost=x)
    return ours(c, peak, accept, rng, waits, {"no user number": None, "half the users": 0.5, "twice the users": 2.0}.get(name, 1.0))


KUBERNETES = [("rate", x) for x in (0.5, 0.65, 0.75, 0.85)] + [("cpu", x) for x in (0.4, 0.5, 0.6, 0.7)]
PARTS = {"no waiting": (5, 7, 10, 14, 20), "no forecast": (1.2, 1.5, 1.8, 2.2), "all requests equal": (1.0, 1.2, 1.5, 1.8)}
NEW = [("new", x) for x in (1.0, 1.2, 1.4, 1.7)]
ALL = [*KUBERNETES, *(("fixed", x) for x in (0.65, 0.8, 1.0)), ("judged, no top-up", 3.5), *NEW, *((n, 1.2) for n in ("no user number", "half the users", "twice the users")), *((n, x) for n, xs in PARTS.items() for x in xs)]
FEW = [*KUBERNETES, ("new", 1.2), ("no user number", 1.2)]


def one(args):
    bins, boot, seed, arms, world = args
    rng = random.Random(zlib.crc32(repr((boot, seed)).encode()))
    peak, services, accept, kind = tickets() if boot == "tickets" else made_up(rng, boot) if boot else shop()
    asked, out = arrivals(peak, level(bins), rng, WORLDS[world].get("mix")), {}
    for arm in arms:
        total, cpu, pods = [0.0] * len(asked), 0.0, [0] * (BINS + 12)
        for i, (n, c) in enumerate(services.items()):
            its = random.Random(seed * 100 + i)
            took, held, log = serve(asked, c, scaler(arm, c, peak, accept, its, WORLDS[world].get("every", 15)), its, 1.0 if boot else FACTOR.get(n, 1.0), WORLDS[world])
            total, cpu, pods = [a + b for a, b in zip(total, took)], cpu + held, [a + b for a, b in zip(pods, log)]
        out[arm] = (*poor(asked, total, accept, kind), cpu, max(pods))
    return out


def at(points, cpu):
    """Poor seconds on straight lines between these settings, at this CPU. None outside them."""
    points = sorted(points)
    return next((x + (y - x) * (cpu - a) / (b - a) for (a, x), (b, y) in zip(points, points[1:]) if a <= cpu <= b), None)


def show(rows, arms):
    mean = {a: (st.mean(r[a][2] for r in rows), st.mean(r[a][0] for r in rows)) for a in arms}
    line = lambda name: [mean[a] for a in arms if a[0] == name]          # noqa: E731
    out = {}
    for a in arms:
        cpu, late = mean[a]
        best = min((x for x in (at(line("rate"), cpu), at(line("cpu"), cpu)) if x is not None), default=None)
        text = f"  {a[0]:20s}{a[1]:5g}  poor {late:6.1f} s   CPU {cpu:6.0f}   " + ", ".join(f"{k} {st.mean(r[a][1][k] for r in rows if k in r[a][1]):.0f}" for k in sorted({k for r in rows for k in r[a][1]}))
        if a[0] not in ("rate", "cpu") and best:
            out[a] = 1 - late / best
            text += f"   {out[a]:+.0%} less poor than Kubernetes' better kind at the same CPU ({best:.0f} s)"
        print(text)
    if ("new", 1.7) in mean:
        for part in PARTS:
            gains = [1 - at(line("new"), cpu) / late for cpu, late in line(part) if at(line("new"), cpu) is not None and late]
            out[part] = st.mean(gains) if gains else None
            print(f"  the new rule against itself with '{part}', at the same CPU: " + (f"{out[part]:+.0%} less poor service ({len(gains)} settings)" if gains else "no overlap"))
    return mean, out


def runs(launches, step, seed, out=None):
    todo = [("shop", 0, "", ALL, step)] + [(f"made-up applications, start-up {b} s", b, "", ALL, 2 * step) for b in (5, 15, 40)] + [
        (f"{n}: {w}", b, w, ALL if "mix" in WORLDS[w] else FEW, 2 * step) for w in WORLDS if w for n, b in (("shop", 0), ("made-up, 15 s", 15))]
    saved = {}
    with Pool() as pool:
        for name, boot, world, arms, every in todo:
            print(f"\n{name}", flush=True)
            rows = pool.map(one, [(x["bins"], boot, seed + k, arms, world) for k, x in enumerate(launches) if k % every == 0], chunksize=1)
            mean, gain = show(rows, arms)
            saved[name] = {"mean": {f"{a} {x:g}": v for (a, x), v in mean.items()}, "gain": {k if isinstance(k, str) else f"{k[0]} {k[1]:g}": v for k, v in gain.items()},
                           "runs": [{f"{a} {x:g}": (r[a, x][0], round(r[a, x][2])) for a, x in arms} for r in rows]}
    if out:
        out.write_text(json.dumps(saved))


def check():
    import judge
    import shop_study as study
    names, found = {"hpa_rate": "rate", "hpa_cpu": "cpu"}, {}
    for out in sorted((study.HERE / "trials").glob("*/hpa_*-pattern-*")):
        arm, x, _, p = out.name.rsplit("-", 3)
        if arm in names and (out / "done").exists() and int(p) in (6, 7, 8, 9, 16, 17):
            knots = json.loads((study.HERE / f"patterns/launch-{p}.json").read_text())["knots"]
            found.setdefault((names[arm], float(x)), []).append((study.score(out), [judge.line(knots, 5 * i + 2.5) for i in range(BINS)]))
    for arm, rows in found.items():
        got = [one((levels, 0, k, [arm], ""))[arm] for levels_ in rows for levels in [levels_[1]] for k in range(2)]
        print(f"{arm}: {len(rows)} runs. Poor s, cluster {st.mean(r[0][0] for r in rows):.0f}, simulated {st.mean(g[0] for g in got):.0f}. CPU, cluster {st.mean(r[0][1] for r in rows):.0f}, simulated {st.mean(g[2] for g in got):.0f}")


def traffic(place):
    import judged
    import launches
    ranked = judged.launches(judged.web_calls(place / f"invocations_per_function_md.anon.d{d:02d}.csv") for d in range(1, judged.DAYS + 1))[85:155]
    rng = random.Random(20270102)
    (ROOT / "simulation/waits.json").write_text(json.dumps([{"app": a[:8], "start": f, "calls": sum(x), "bins": launches.bins(x, rng)} for a, f, x in ranked]))
    print(len(ranked), "launches with", min(sum(r[2]) for r in ranked), "to", max(sum(r[2]) for r in ranked), "calls")


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or ["?"]
    if what == "check":
        check()
    elif what == "try":
        runs(json.loads((ROOT / "simulation/launches.json").read_text()), int(rest[0]) if rest else 4, 1000)
    elif what == "tickets":
        with Pool() as pool:
            rows = pool.map(one, [(x["bins"], "tickets", 3000 + k, ALL, "") for k, x in enumerate(json.loads((ROOT / "simulation/launches.json").read_text())) if k % 2 == 0], chunksize=1)
        show(rows, ALL)
        print({f"{a} {x:g}": max(r[a, x][3] for r in rows) - 28 for a, x in ALL if (a, x) in KUBERNETES + NEW}, "pods more than one each, at most")
    elif what == "traffic":
        traffic(Path(rest[0]))
    elif what == "test":
        runs(json.loads((ROOT / "simulation/waits.json").read_text()), 1, 5000, ROOT / "simulation/waits-test.json")
    else:
        raise SystemExit(__doc__)
