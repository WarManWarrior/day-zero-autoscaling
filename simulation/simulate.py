"""SIMULATION, not evidence. Replays traffic against an autoscaler's decisions, to choose settings before spending cluster time.

  python3 simulation/simulate.py check       replay the shop's real runs and compare with what the cluster did
  python3 simulation/simulate.py held-out    the comparison fixed in simulation/README.md; writes held-out.json
  python3 simulation/simulate.py rules       one shortage is enough, against weighted averages and against reacting to slow requests
  python3 simulation/simulate.py plan        the launch plan on new applications whose pods start in 5, 15 and 40 s; writes plan.json
  python3 simulation/simulate.py next        the seeded forecast on unseen windows (docs/NOVELTY.md); writes next-test.json
  python3 simulation/simulate.py final       the same with the borrowed CPU top-up; writes final-test.json
  python3 simulation/simulate.py slowdown    pods that slow each other down (docs/SLOWDOWN.md); writes slowdown.json
  python3 simulation/simulate.py learning    not simulated: tests cost learning on CPU readings saved in the pilot's real runs

Our method is the real code from pilot/controllers/day_zero.py. The cluster, the ordinary autoscaler and most applications are made up.
"""
import csv
import json
import math
import random
import statistics as st
import sys
from dataclasses import replace
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pilot/controllers"))
from day_zero import CostLearner, Crowd, DayZeroPolicy, LaunchPlan, Misses, ReplicaLimits, RouteCosts, TopUp  # noqa: E402

SHOP = ROOT / "shop/study"
MAX_PODS, STEP, WINDOW = 8, 5.0, 600
FILLS = (0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90)


# --- one service -------------------------------------------------------------------------------------------------------------------
def run(series, costs, decide, boot, slow=1.0, linger=4.0, watch=None, top_up=None, slowdown=None, think=None, worth=1.0):
    """series: [(second, {route: requests/s})]. Returns (CPU set aside in core-seconds, seconds in which work waits longer than `slow`
    or memory runs out).
    top_up(second, rates, waiting core-seconds, ready pods), asked every second with the counts of the last 5 s, says how many times its usual CPU
    a ready pod gets. It works after 1 s, giving it back takes 4 s, and all of it counts as CPU set aside.
    slowdown(ready pods, rates): how many times its usual CPU a request really takes (pods share a machine). None: always 1.
    think: seconds a user waits between two requests. Then users who wait for a slow answer ask for less, as on the cluster. None: they never do.
    worth: how much more work a pod does with extra CPU. 1: twice the CPU, twice the work.
    A new pod serves after `boot`; a removed one holds its CPU for `linger`; an overloaded pod gets less done; callers give up in the end."""
    ready_at, leaving, waiting, held, late, was_late = [-1e9], [], 0.0, 0.0, 0.0, 0.0
    sizes = [1.0]                                           # of the last 4 s
    busy = []                                               # share of the ready pods' CPU in use, each second
    patience, rates = 1.0, series[0][1]
    for (t, _), (t2, coming) in zip(series, series[1:]):
        if patience < 1:
            coming = {r: v * patience for r, v in coming.items()}
        if watch is not None:
            watch["slow"], watch["use"], watch["size"] = late > was_late, st.mean(busy[-15:] or [0]), sizes[-1]
            watch["settled"] = t - max(ready_at) >= 15          # no pod is starting or has just become ready
        was_late = late
        n = decide(t, rates, len(ready_at))
        ready_at += [t + boot] * (n - len(ready_at))
        if len(ready_at) > n:
            ready_at.sort()
            leaving += [t + linger] * (len(ready_at) - n)
            ready_at = ready_at[:n]
        memory = costs.pods_for_memory(coming, 1.0)             # more pods than are ready: they run out of memory
        usual, h = costs.demand(coming), (t2 - t) / 5
        for i in range(5):
            u = t + i * h
            leaving = [x for x in leaving if x > u]
            ready = max(1, sum(x <= u for x in ready_at))
            serving = ready * costs.pod_cores * (1 + worth * (sizes[-1] - 1))
            demand = usual * slowdown(ready, coming) if slowdown else usual
            if top_up:
                last_5 = {r: ((5 - i) * rates.get(r, 0.0) + i * coming.get(r, 0.0)) / 5 for r in {**rates, **coming}}
                sizes = [*sizes, top_up(u, last_5, waiting, ready)][-5:]
            if waiting > 0.3 * costs.pod_cores:
                serving *= 0.8                      # on the laptop a full pod fell from 109 to 82 requests/s
            busy.append(min(1.0, (waiting / h + demand) / serving))
            waiting = max(0.0, waiting + (demand - serving) * h)
            if 0 <= u < WINDOW:
                held += (len(ready_at) + len(leaving) + ready * (max(sizes) - 1)) * costs.pod_cores * h
                late += h * (waiting / serving > slow or memory > ready)
            waiting = min(waiting, max(slow, 3.0) * serving)
        rates, patience = coming, think / (think + waiting / serving) if think else 1.0
    return held, late


# --- autoscalers -------------------------------------------------------------------------------------------------------------------
def before_fix(costs, fill=0.75, forecast=True):
    p = DayZeroPolicy(costs, fill=fill, forecast=forecast, chance=2.0, limits=ReplicaLimits(n_max=MAX_PODS))
    return lambda t, r, n: p.decide(t, r, n)["pods"]


def steady(costs, **settings):
    p = DayZeroPolicy.steady(costs, limits=ReplicaLimits(n_max=MAX_PODS), **settings)
    return lambda t, r, n: p.decide(t, r, n)["pods"]


def steady_no_forecast(costs, **settings):
    return steady(costs, forecast=False, **settings)


def on_rate(costs, fill=0.75):
    """An HPA on request rate with a perfect idea of what the average request costs, averaged over 15 s."""
    limits, past = ReplicaLimits(n_max=MAX_PODS), []

    def decide(t, rates, n):
        past.append(costs.demand(rates))
        return limits.settle(t, st.mean(past[-3:]) / (costs.pod_cores * fill), n)
    return decide


ARMS = {"on_rate": on_rate, "before_fix": before_fix, "steady": steady, "steady_no_forecast": steady_no_forecast}


# --- applications and traffic -----------------------------------------------------------------------------------------------------
def poisson(rng, mean):
    if mean > 60:
        return max(0, round(rng.gauss(mean, math.sqrt(mean))))
    k, p, stop = 0, rng.random(), math.exp(-mean)
    while p > stop:
        k, p = k + 1, p * rng.random()
    return k


def application(rng):
    """({action: share}, costs of each service): 4-14 actions, some rare and up to 1,000 times heavier than others, in 3-10 services."""
    n = rng.randint(4, 14)
    weight = [rng.paretovariate(0.8) for _ in range(n)]
    share = {f"r_{i}": w / sum(weight) for i, w in enumerate(weight)}
    services = []
    for _ in range(rng.randint(3, 10)):
        cost = {a: 10 ** rng.uniform(-3.3, 0) for a in rng.sample(sorted(share), rng.randint(1, n))}
        pod, busy = rng.choice([0.2, 0.25, 0.5, 1.0]), rng.choice([0.3, 0.8, 1.5, 2.5, 4.0])       # busy pods at 200 requests/s
        scale = busy * pod / sum(200 * share[a] * c for a, c in cost.items())
        services.append(RouteCosts({a: min(3.0, cost[a] * scale) if a in cost else 1e-9 for a in share}, pod, rng.uniform(4, 40)))
    return share, services


def traffic(rng, share, knots):
    """600 users at the pattern's peak, each asking for something every 3 s."""
    none = dict.fromkeys(share, 0.0)
    return [(-10.0, none), (-5.0, none)] + [
        (float(t1), {a: poisson(rng, (u0 + u1) / 2 / 3 * STEP * s) / STEP for a, s in share.items()})
        for (_, u0), (t1, u1) in zip(knots, knots[1:])]


def made_up(patterns, seed, each):
    """[[(costs, series, slow)] for each application and pattern]"""
    rng, out = random.Random(seed), []
    for knots in patterns:
        for _ in range(each):
            share, services = application(rng)
            series = traffic(rng, share, knots)
            out.append([(c, series, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores)) for c in services])
    return out


def shop_runs(arm):
    """[(pattern, [(service, costs, series as logged, pods as decided)])] from the shop's real runs."""
    costs, out = json.loads((SHOP / "costs.json").read_text()), []
    for pattern in range(1, 6):
        folder = SHOP / f"runs/{arm}/{pattern}"
        began, rows = float((folder / "start.txt").read_text()), {s: [] for s in costs}
        for line in (folder / "scaler.log").read_text().splitlines():
            x = json.loads(line) if line.startswith("{") else {}
            if x.get("event") == "decision":
                rows[x["service"]].append((x["time"] - began, x["rates"], x["pods"]))
        out.append((pattern, [(s, RouteCosts(c["cpu_seconds"], c["pod_cores"], c["startup_seconds"]), [r[:2] for r in rows[s]],
                               [r[2] for r in rows[s]]) for s, c in costs.items()]))
    return out


def total(case, arm, settings):
    """Mean (CPU, late) per application, all services added up."""
    each = []
    for services in case:
        got = [run(series, c, ARMS[arm](c, **settings), c.startup_seconds + 1, slow) for c, series, slow in services]
        each.append((sum(g[0] for g in got), sum(g[1] for g in got)))
    return [st.mean(x) for x in zip(*each)]


# --- commands ---------------------------------------------------------------------------------------------------------------------
def check():
    sys.path[:0] = [str(ROOT / "shop"), str(SHOP)]
    import shop_study
    for arm, fill, forecast in (("ours", 0.75, True), ("reactive_costs", 0.65, False)):
        for pattern, services in shop_runs(arm):
            cpu = sum(run(series, c, before_fix(c, fill, forecast), c.startup_seconds + 1)[0] for _, c, series, _ in services)
            real = shop_study.score(SHOP / f"runs/{arm}/{pattern}")[1]
            print(f"{arm} pattern {pattern}: simulated {cpu:.0f} core-s, real {real:.0f} ({cpu / real - 1:+.1%})")


def job(args):
    name, seed, patterns, each, arm, settings = args
    case = made_up(patterns, seed, each) if patterns else [
        [(c, series, 5.0 if s in ("photos", "reports") else 1.0) for s, c, series, _ in services]
        for source in ("ours", "reactive_costs") for _, services in shop_runs(source)]
    return name, arm, settings, total(case, arm, settings)


def compare(sets, out):
    jobs = [(name, seed, patterns, each, arm, {"fill": f}) for name, (seed, patterns, each) in sets.items() for arm in ARMS for f in FILLS]
    with Pool() as pool:
        rows = pool.map(job, jobs, chunksize=1)
    out.write_text(json.dumps([{"set": n, "arm": a, **s, "cpu": round(r[0], 1), "late": round(r[1], 2)} for n, a, s, r in rows], indent=1))
    for name in sets:
        print(name)
        for arm in ARMS:
            print(f"  {arm:19}", "  ".join(f"{s['fill']:.2f}: {r[0]:.0f}/{r[1]:.0f}" for n, a, s, r in rows if (n, a) == (name, arm)))


def late_at(rows, name, arm, cpu):
    """Seconds late at this much CPU, on a straight line between the two nearest fill targets."""
    line = sorted((r["cpu"], r["late"]) for r in rows if (r["set"], r["arm"]) == (name, arm))
    for (c0, l0), (c1, l1) in zip(line, line[1:]):
        if c0 <= cpu <= c1:
            return l0 + (l1 - l0) * (cpu - c0) / (c1 - c0)
    return None


def judge(rows):
    for name in dict.fromkeys(r["set"] for r in rows):
        ours = next(r for r in rows if (r["set"], r["arm"], r["fill"]) == (name, "steady", 0.85))
        rate = next(r for r in rows if (r["set"], r["arm"], r["fill"]) == (name, "on_rate", 0.75))
        was = next(r for r in rows if (r["set"], r["arm"], r["fill"]) == (name, "before_fix", 0.75))
        off, same = late_at(rows, name, "steady_no_forecast", ours["cpu"]), late_at(rows, name, "on_rate", ours["cpu"])
        ok = ours["late"] <= 0.7 * rate["late"] and ours["cpu"] <= 1.1 * rate["cpu"]
        print(f"{name}: {'PASS' if ok else 'FAIL'}: late {ours['late']:.1f} s against {rate['late']:.1f} ({ours['late'] / rate['late'] - 1:+.0%}), "
              f"CPU {ours['cpu'] / rate['cpu'] - 1:+.1%} (before the fix {was['cpu'] / rate['cpu'] - 1:+.1%}, late {was['late']:.1f} s)")
        for what, x in (("no forecast", off), ("rate autoscaler", same)):
            print(f"  at the same CPU, {what}: " + ("out of range" if x is None else f"{x:.1f} s late; ours {ours['late'] / x - 1:+.0%}"))


def learning():
    """Predict the CPU of the pilot's real launch runs from the costs measured beforehand, and from costs learned as the run goes on."""
    out = []
    for folder in sorted((ROOT / "pilot/runs/launch").glob("*/[1-5]")):
        costs, answered, use = RouteCosts.load(ROOT / "pilot/costs/v1.json"), {}, {}
        for s in json.loads((folder / "haproxy_backend_http_responses_total.json").read_text())["data"]["result"]:
            if s["metric"]["code"] == "2xx" and s["metric"]["proxy"].startswith("r_"):
                for t, v in s["values"]:
                    answered.setdefault(t, {})[s["metric"]["proxy"]] = float(v)
        for r in csv.DictReader((folder / "cpu.csv").open()):
            use.setdefault(r["pod"], {})[datetime.fromisoformat(r["reading_time"].replace("Z", "+00:00")).timestamp()] = float(r["cores"])
        ready = [(float(r["epoch"]), int(r["ready_v1"])) for r in csv.DictReader((folder / "pods.csv").open())]
        learner, seen = CostLearner(), []
        learn = learner.learn

        def noted(rates, used, pods, c):
            if used < learner.full * pods * c.pod_cores and c.demand(rates) > 0.05 * c.pod_cores:
                seen.append((abs(c.demand(rates) / used - 1), abs(learner.apply(c).demand(rates) / used - 1)))
            learn(rates, used, pods, c)
        learner.learn = noted
        for t in sorted(answered):
            n = next((k for e, k in reversed(ready) if e <= t), 0)
            now = {p: max((x for x in v.items() if t - 60 < x[0] <= t - 1), default=None) for p, v in use.items()}
            now = {p: v for p, v in now.items() if v}
            names = sorted(now, key=lambda p: min(use[p]))[:n]
            pods = frozenset(names) if n and len(names) == n else frozenset()
            learner.observe(t, pods, (str(max((v[0] for v in now.values()), default=0)), {p: v[1] for p, v in now.items()}), answered[t], costs)
        later = seen[1:]
        out.append([st.mean(x) for x in zip(*later)])
        print(f"{folder.parent.name} {folder.name}: {len(later)} predictions, off by {out[-1][0]:.0%} as measured, {out[-1][1]:.0%} as learned; "
              f"now x {', '.join(f'{r[2:]} {v:.2f}' for r, v in learner.times.items())}")
    print(f"all {len(out)} runs: off by {st.mean(x[0] for x in out):.1%} as measured, {st.mean(x[1] for x in out):.1%} as learned")


def patterns():
    return {k: [x["knots"] for x in v] for k, v in json.loads((HERE / "patterns.json").read_text()).items()}


def with_memory(case, seed):
    """Give every service a memory cost, so that at the same traffic it needs from a fifth to three times as many pods for memory as for CPU."""
    rng = random.Random(seed)
    out = []
    for services in case:
        row = []
        for c, series, slow in services:
            times = 10 ** rng.uniform(-0.7, 0.5)
            row.append((replace(c, pod_memory_mb=100.0, memory_mb_seconds={
                r: x / c.pod_cores * 100 * times * rng.uniform(0.7, 1.3) for r, x in c.cpu_seconds.items()}), series, slow))
        out.append(row)
    return out


def averaged(learn):
    """CPU and memory weighted equally. With `learn`, each decision moves the weights a little towards the scarcer one."""
    class Weighted(DayZeroPolicy):
        weight = 0.5

        def combine(self, cpu, memory):
            if learn and max(cpu, memory) > 0:
                self.weight += learn * ((cpu >= memory) - self.weight)
            return self.weight * cpu + (1 - self.weight) * memory
    return Weighted


def rule(name):
    kind = {"equal weights": averaged(0), "weights that adapt": averaged(0.05)}.get(name, DayZeroPolicy)

    def make(costs, watch):
        limits = ReplicaLimits(n_max=MAX_PODS)
        p = kind.steady(replace(costs, pod_memory_mb=None) if name == "CPU only" else costs, limits=limits)

        def decide(t, rates, n):
            # As on the cluster, a new reading of the pods' CPU comes every 15 s.
            drowning = name == "scarcer one, and one more pod when all pods are full" and round(t) % 15 == 0 and watch["use"] > 0.95
            pods = p.decide(t, rates, n, drowning=drowning)["pods"]
            if name == "scarcer one, and one more pod whenever requests are slow" and watch["slow"]:
                pods = min(MAX_PODS, max(pods, n + 1))
                limits._recent.append((t, pods))
            return pods
        return decide
    return make


def rules():
    p = patterns()
    for title, case in (("made-up apps, memory matters", with_memory(made_up(p["new"][:5], 4, 8), 5)), ("made-up apps, CPU only", made_up(p["new"][:5], 4, 8))):
        print(title)
        for name in ("scarcer one", "scarcer one, and one more pod when all pods are full",
                     "scarcer one, and one more pod whenever requests are slow",
                     *(("CPU only", "equal weights", "weights that adapt") if "memory" in title else ())):
            each = []
            for services in case:
                got = []
                for c, series, slow in services:
                    watch = {"slow": False, "use": 0.0}
                    got.append(run(series, c, rule(name)(c, watch), c.startup_seconds + 1, slow, watch=watch))
                each.append([sum(x) for x in zip(*got)])
            cpu, late = (st.mean(x) for x in zip(*each))
            print(f"  {name:57} {cpu:6.0f} core-s, {late:5.0f} s short")


def planned(costs, peak, fill=1.0, **crowd):
    p = DayZeroPolicy.planned(costs, peak, fill=fill, limits=ReplicaLimits(n_max=MAX_PODS), crowd=Crowd(peak, **crowd))
    return lambda t, r, n: p.decide(t, r, n)["pods"]


def rate_with_plan(costs, peak, fill=0.75, share=0.3):
    """The request-rate autoscaler, with the smallest number of pods for each service taken from our plan for an idle service."""
    plan = LaunchPlan(peak, share=share)
    least = min(MAX_PODS, math.ceil(plan.pods(dict.fromkeys(peak, 0.0), costs.startup_seconds + STEP, costs, MAX_PODS) - 1e-9))
    rate = on_rate(costs, fill)
    return lambda t, r, n: max(least, rate(t, r, n))


BOOTS = 5, 15, 40
PLAN_SETS = {"busy apps": 81, "other apps": 82}       # real calls every 5 s: fresh.json
PLAN_ARMS = {
    "on_rate": lambda c, peak, f: on_rate(c, f), "on_rate, our plan": rate_with_plan, "planned": planned,
    "planned, no look-ahead": lambda c, peak, f: planned(c, peak, f, damping_seconds=1e-9),
    "planned, no frequency weights": lambda c, peak, f: planned(c, peak, f, usual=0.0),
    "planned, 30% too few users expected": lambda c, peak, f: planned(c, {r: 0.7 * v for r, v in peak.items()}, f),
    "planned, 30% too many": lambda c, peak, f: planned(c, {r: 1.3 * v for r, v in peak.items()}, f)}
CHOSEN = 1.0


def plan_traffic(name, rng, file="fresh.json", each=3):
    """One application's traffic after another: ({action: share}, services, series)"""
    for x in json.loads((HERE / file).read_text()):
        if x["set"] == name:
            top = max(st.mean(x["bins"][max(0, i - 1):i + 2]) for i in range(120))  # 15 s, so that one odd count doesn't set the scale
            for _ in range(each):
                share, services = application(rng)
                yield share, services, [(STEP * (i + 1), {a: poisson(rng, 200 * n / top * STEP * s) / STEP for a, s in share.items()})
                                        for i, n in enumerate(x["bins"])]


def plan_job(args):
    name, boot, arm, fill = args
    got = []
    for share, services, series in plan_traffic(name, random.Random(PLAN_SETS[name])):
        none, peak = dict.fromkeys(share, 0.0), {a: 200 * s for a, s in share.items()}
        # As on the cluster, the autoscaler runs for an idle minute before the first user.
        full = [(float(t), none) for t in range(-60, 1, 5)] + series
        one = [run(full, c, PLAN_ARMS[arm](c, peak, fill), c.startup_seconds + 1, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores))
               for c in (replace(c, startup_seconds=float(boot)) for c in services)]
        got.append([sum(x) for x in zip(*one)])
    return [st.mean(x) for x in zip(*got)]


# --- the last test of the elastic method (docs/METHOD_SEARCH.md) ---------------------------------------------------------------------
LAST_SETS = {"busy apps": 91, "other apps": 92}       # windows nobody had looked at: last.json
SHARES = 0.35, 0.5, 0.65


def elastic(costs, peak, guess=1.0, share=0.5, top_up=True, **crowd):
    """(decide, top_up). `guess`: how many of the users who will come were expected."""
    peak = {r: v * guess * 0.8 for r, v in peak.items()}
    p = DayZeroPolicy.elastic(costs, peak, trust=1.0, limits=ReplicaLimits(n_max=MAX_PODS), plan=LaunchPlan(peak, share=share, rise=0.002),
                              crowd=Crowd(peak, **{"damping_seconds": 5.0, **crowd}))
    size = lambda t, rates, waiting, ready: p.top_up.size(t, costs.demand(rates) * max(1.0, p._growth), waiting, ready, costs)     # noqa: E731
    return lambda t, r, n: p.decide(t, r, n)["pods"], size if top_up else None


def with_top_up(decide, costs):
    top_up = TopUp()
    return decide, lambda t, rates, waiting, ready: top_up.size(t, costs.demand(rates), waiting, ready, costs)


FILLS = 0.70, 0.75, 0.80, 0.85
LAST_ARMS = {       # name: (settings to try, how to make it). The first four: the method as fixed, and it without each of its parts
    "elastic": (SHARES, lambda c, peak, x: elastic(c, peak, share=x)),
    "elastic, no look-ahead": ((*SHARES, 0.8), lambda c, peak, x: elastic(c, peak, share=x, damping_seconds=1e-9)),
    "elastic, no frequency weights": (SHARES, lambda c, peak, x: elastic(c, peak, share=x, usual=0.0)),
    "elastic, no top-up": ((0.5,), lambda c, peak, x: elastic(c, peak, share=x, top_up=False)),
    **{f"elastic, {name} users expected": ((0.5,), lambda c, peak, x, g=g: elastic(c, peak, guess=g, share=x))
       for name, g in (("half the", 0.5), ("30% too few", 0.7), ("30% too many", 1.3))},
    "on_rate": ((0.75,), lambda c, peak, x: (on_rate(c, x), None)),
    "on_rate with top-up": (FILLS, lambda c, peak, x: with_top_up(on_rate(c, x), c)),
    "on_rate with top-up and plan": (FILLS, lambda c, peak, x: with_top_up(rate_with_plan(c, {r: 0.8 * v for r, v in peak.items()}, x, 0.5), c))}


def last_job(args):
    name, boot, arm, setting = args
    got = []
    for k, (share, services, series) in enumerate(plan_traffic(name, random.Random(LAST_SETS[name]), "last.json", {"busy apps": 12, "other apps": 4}[name])):
        full = [(float(t), dict.fromkeys(share, 0.0)) for t in range(-60, 1, 5)] + series
        one = []
        for i, c in enumerate(services):
            # In a third of the services a pod can't use more CPU than it has, as with one busy thread on a whole processor.
            c = replace(c, startup_seconds=float(boot), top_up=1.0 if (k + i) % 3 == 0 else 2.0)
            decide, top_up = LAST_ARMS[arm][1](c, {a: 200 * s for a, s in share.items()}, setting)
            one.append(run(full, c, decide, boot + 1, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores), top_up=top_up))
        got.append([sum(x) for x in zip(*one)])
    return [st.mean(x) for x in zip(*got)]


def last():
    jobs = [(s, b, a, x) for s in LAST_SETS for b in BOOTS for a, (settings, _) in LAST_ARMS.items() for x in settings]
    with Pool() as pool:
        rows = [{"set": f"{s}, pods start in {b} s", "arm": a, "setting": x, "cpu": round(r[0], 1), "late": round(r[1], 2)}
                for (s, b, a, x), r in zip(jobs, pool.map(last_job, jobs, chunksize=1))]
    (HERE / "last-test.json").write_text(json.dumps(rows, indent=1))
    report_last(rows)


def report_last(rows):
    for name in dict.fromkeys(r["set"] for r in rows):
        at = {(r["arm"], r["setting"]): (r["cpu"], r["late"]) for r in rows if r["set"] == name}
        (cpu0, late0), chosen = at["on_rate", 0.75], at["elastic", 0.5]
        print(f"{name}: on_rate late {late0:.0f} s, CPU {cpu0:.0f}")
        for arm in LAST_ARMS:
            cpu, late = at.get((arm, 0.5), at.get((arm, 0.75)))
            ok = late <= 0.7 * late0 and late <= late0 - 10 and cpu <= 1.1 * cpu0
            same = late_at(rows, name, arm, chosen[0])
            print(f"  {arm:38s} late {late:4.0f} ({late / late0 - 1:+.0%}), CPU {cpu / cpu0 - 1:+.1%} {'meets' if ok else 'misses'} the rule"
                  + (f"; at elastic's CPU late {same / chosen[1] - 1:+.0%} against elastic" if same is not None and arm != "elastic" else ""))


# --- the test of the seeded method (docs/NOVELTY.md) --------------------------------------------------------------------------------
NEXT_SETS = {"busy apps": (101, 9), "other apps": (102, 3)}     # seed, made-up applications for each window of next.json


def seeded(costs, peak, guess=1.0, times=3.5, first=0.08, fixed=None, even_mix=False, **crowd):
    """`fixed`: no forecast at all, only this constant share of the busiest moment as spare room."""
    peak = {r: guess * (sum(peak.values()) / len(peak) if even_mix else v) for r, v in peak.items()}
    settings = {"top_up": False, "trust": 1.0, "misses": None, "plan": LaunchPlan(peak, share=0.0, rise=fixed / (costs.startup_seconds + STEP))} if fixed else {"top_up": False, "trust": 1.0, "misses": Misses(first, times)}
    p = DayZeroPolicy.seeded(costs, peak, limits=ReplicaLimits(n_max=MAX_PODS), crowd=Crowd(peak, **{"damping_seconds": 1e-9 if fixed else 4.0, **crowd}), **settings)
    return lambda t, r, n: p.decide(t, r, n)["pods"]


def rate_with_launch_pods(costs, peak, fill):
    """Kubernetes by request rate, never below the number of pods our method starts with before launch."""
    least = seeded(costs, peak)(0.0, dict.fromkeys(peak, 0.0), 1)
    rate = on_rate(costs, fill)
    return lambda t, r, n: max(least, rate(t, r, n))


TIMES = 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0
NEXT_ARMS = {
    "seeded": (TIMES, lambda c, peak, x: seeded(c, peak, times=x)),
    "no forecast, fixed room": ((0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5), lambda c, peak, x: seeded(c, peak, fixed=x)),
    "forecast not seeded": (TIMES, lambda c, peak, x: seeded(c, peak, times=x, first=0.0)),
    "no trend": (TIMES, lambda c, peak, x: seeded(c, peak, times=x, damping_seconds=1e-9)),
    "no request weights": (TIMES, lambda c, peak, x: seeded(c, peak, times=x, usual=0.0)),
    "half the users expected": ((3.5,), lambda c, peak, x: seeded(c, peak, guess=0.5)),
    "30% too few users expected": ((3.5,), lambda c, peak, x: seeded(c, peak, guess=0.7)),
    "30% too many users expected": ((3.5,), lambda c, peak, x: seeded(c, peak, guess=1.3)),
    "every request expected equally often": ((3.5,), lambda c, peak, x: seeded(c, peak, even_mix=True)),
    "on_rate": ((0.55, 0.6, 0.65, 0.7, 0.75), lambda c, peak, x: on_rate(c, x)),
    "on_rate with our launch pods": ((0.55, 0.6, 0.65, 0.7, 0.75, 0.8), lambda c, peak, x: rate_with_launch_pods(c, peak, x))}


def next_job(args):
    name, boot, arm, setting = args
    seed, each = NEXT_SETS[name]
    got = []
    for share, services, series in plan_traffic(name, random.Random(seed), "next.json", each):
        full = [(float(t), dict.fromkeys(share, 0.0)) for t in range(-60, 1, 5)] + series
        one = [run(full, c, NEXT_ARMS[arm][1](c, {a: 200 * s for a, s in share.items()}, setting), boot + 1, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores))
               for c in (replace(c, startup_seconds=float(boot)) for c in services)]
        got.append([sum(x) for x in zip(*one)])
    return [st.mean(x) for x in zip(*got)]


def next_test():
    jobs = [(s, b, a, x) for s in NEXT_SETS for b in BOOTS for a, (settings, _) in NEXT_ARMS.items() for x in settings]
    with Pool() as pool:
        rows = [{"set": f"{s}, pods start in {b} s", "arm": a, "setting": x, "cpu": round(r[0], 1), "late": round(r[1], 2)}
                for (s, b, a, x), r in zip(jobs, pool.map(next_job, jobs, chunksize=1))]
    (HERE / "next-test.json").write_text(json.dumps(rows, indent=1))
    report_next(rows)


def report_next(rows):
    extra = {}
    for name in dict.fromkeys(r["set"] for r in rows):
        at = {(r["arm"], r["setting"]): (r["cpu"], r["late"]) for r in rows if r["set"] == name}
        (cpu0, late0), chosen = at["on_rate", 0.75], at["seeded", 3.5]
        print(f"{name}: on_rate late {late0:.0f} s, CPU {cpu0:.0f}")
        for arm in NEXT_ARMS:
            if (arm, 3.5) in at and arm not in ("forecast not seeded", "no trend", "no request weights"):
                cpu, late = at[arm, 3.5]
                ok = late <= 0.7 * late0 and late <= late0 - 10 and cpu <= 1.1 * cpu0
                print(f"  {arm:38s} late {late:4.0f} ({late / late0 - 1:+.0%}), CPU {cpu / cpu0 - 1:+.1%} {'meets' if ok else 'misses'} the rule")
            else:
                same = late_at(rows, name, arm, chosen[0])
                print(f"  {arm:38s} at the same CPU: " + ("out of range" if same is None else f"late {same:.0f}, {same / chosen[1] - 1:+.0%} against seeded"))
                extra.setdefault(arm, []).append(None if same is None else same / chosen[1] - 1)
    for arm, x in extra.items():
        known = [v for v in x if v is not None]
        print(f"{arm}: late {st.mean(known):+.0%} on average over {len(known)} sets" if known else f"{arm}: never comparable")


# --- the second test: the seeded forecast with the borrowed top-up, against Kubernetes with the same (docs/NOVELTY.md) ----------------------
FINAL_SETS = {"busy apps": (111, 3), "other apps": (112, 2)}


def helped(costs, peak, guess=1.0, times=2.2, fixed=None, **crowd):
    """seeded() with the CPU top-up: (decide, top_up). `fixed`: no forecast at all, for pods or for CPU, only this constant spare room."""
    peak = {r: guess * v for r, v in peak.items()}
    p = DayZeroPolicy.seeded(costs, peak, trust=1.0, limits=ReplicaLimits(n_max=MAX_PODS), misses=None if fixed else Misses(times=times),
                             crowd=Crowd(peak, **{"damping_seconds": 1e-9 if fixed else 4.0, **crowd}))
    p.costs = costs
    p.plan = replace(p.plan, share=3.5 * 0.08 * math.sqrt((costs.startup_seconds + STEP) / 20))       # as in that test
    if fixed:
        p.plan = replace(p.plan, rise=fixed / (costs.startup_seconds + STEP))
    return (lambda t, r, n: p.decide(t, r, n)["pods"]), lambda t, rates, waiting, ready: p.top_up.size(t, costs.demand(rates) * max(1.0, p._growth), waiting, ready, costs)


FEW, FINAL_FILLS = (0.8, 1.4, 1.8, 2.2, 2.6, 3.2), (0.7, 0.75, 0.8, 0.85, 0.9, 0.95)
FINAL_ARMS = {
    "helped": (FEW, lambda c, peak, x: helped(c, peak, times=x)),
    "on_rate": ((0.75,), lambda c, peak, x: (on_rate(c, x), None)),
    "on_rate with launch pods and top-up": (FINAL_FILLS, lambda c, peak, x: with_top_up(rate_with_launch_pods(c, peak, x), c)),
    "on_rate with top-up": (FINAL_FILLS, lambda c, peak, x: with_top_up(on_rate(c, x), c)),
    "no forecast, fixed room": ((0.001, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5), lambda c, peak, x: helped(c, peak, fixed=x)),
    "no request weights": (FEW, lambda c, peak, x: helped(c, peak, times=x, usual=0.0)),
    "elastic, the method before": ((0.5,), lambda c, peak, x: elastic(c, peak, share=x)),
    "seeded, no top-up": ((3.5,), lambda c, peak, x: (seeded(c, peak), None)),
    "half the users expected": ((2.2,), lambda c, peak, x: helped(c, peak, guess=0.5)),
    "30% too few users expected": ((2.2,), lambda c, peak, x: helped(c, peak, guess=0.7)),
    "30% too many users expected": ((2.2,), lambda c, peak, x: helped(c, peak, guess=1.3))}
RIVALS = "on_rate with launch pods and top-up", "on_rate with top-up", "no forecast, fixed room", "no request weights"


def final_job(args):
    name, boot, arm, setting = args
    seed, each = FINAL_SETS[name]
    got = []
    for k, (share, services, series) in enumerate(plan_traffic(name, random.Random(seed), "final.json", each)):
        full = [(float(t), dict.fromkeys(share, 0.0)) for t in range(-60, 1, 5)] + series
        one = []
        for i, c in enumerate(services):
            c = replace(c, startup_seconds=float(boot), top_up=1.0 if (k + i) % 3 == 0 else 2.0)        # as in the last test
            decide, top_up = FINAL_ARMS[arm][1](c, {a: 200 * s for a, s in share.items()}, setting)
            one.append(run(full, c, decide, boot + 1, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores), top_up=top_up))
        got.append([sum(x) for x in zip(*one)])
    return [st.mean(x) for x in zip(*got)]


def final():
    jobs = [(s, b, a, x) for s in FINAL_SETS for b in BOOTS for a, (settings, _) in FINAL_ARMS.items() for x in settings]
    with Pool() as pool:
        rows = [{"set": f"{s}, pods start in {b} s", "arm": a, "setting": x, "cpu": round(r[0], 1), "late": round(r[1], 2)}
                for (s, b, a, x), r in zip(jobs, pool.map(final_job, jobs, chunksize=1))]
    (HERE / "final-test.json").write_text(json.dumps(rows, indent=1))
    report_final(rows)


def report_final(rows):
    longer = {a: [] for a in RIVALS}
    for name in dict.fromkeys(r["set"] for r in rows):
        at = {(r["arm"], r["setting"]): (r["cpu"], r["late"]) for r in rows if r["set"] == name}
        (cpu0, late0), chosen = at["on_rate", 0.75], at["helped", 2.2]
        print(f"{name}: on_rate late {late0:.0f} s, CPU {cpu0:.0f}")
        for arm, (settings, _) in FINAL_ARMS.items():
            if arm in RIVALS:
                same = late_at(rows, name, arm, chosen[0])
                longer[arm].append(None if same is None else same / chosen[1] - 1)
                print(f"  {arm:36s} at our CPU: " + ("out of range" if same is None else f"late {same:.0f}, {same / chosen[1] - 1:+.0%} against ours"))
            elif arm != "on_rate":
                cpu, late = at[arm, 2.2 if arm == "helped" else settings[0]]
                ok = late <= 0.7 * late0 and late <= late0 - 10 and cpu <= 1.1 * cpu0
                print(f"  {arm:36s} late {late:4.0f} ({late / late0 - 1:+.0%}), CPU {cpu / cpu0 - 1:+.1%} {'meets' if ok else 'misses'} the rule")
    for arm, x in longer.items():
        known = [v for v in x if v is not None]
        print(f"{arm}: late {st.mean(known):+.0%} on average over {len(known)} sets" if known else f"{arm}: never comparable")


# --- pods that slow each other down (docs/SLOWDOWN.md) -----------------------------------------------------------------------------------
# How many times its CPU alone a request takes, from the pilot's load tests of v2 with 1, 2, 4 and 8 pods on the laptop.
LAPTOP = ((1, 1.0), (2, 1.0), (4, 1.07), (8, 1.42))
SLOW_SETS = {"busy apps": (121, 4), "other apps": (122, 1)}


def stronger(points, times):
    return tuple((n, 1 + times * (f - 1)) for n, f in points)


def worlds(costs, peak, name):
    """(what really happens, the curve a load test before release would show for this service)"""
    top = max(1.0, costs.pods_for(costs.demand(peak), 1.0, MAX_PODS))
    if name == "own pods":              # a service slows down with its own number of pods, as in the pilot
        real = replace(costs, cpu_factor=LAPTOP)
        return lambda ready, rates: real.factor(ready), LAPTOP
    most = sum(peak.values())           # "shared machine": every service slows down with how busy the whole application is
    full = lambda x: 1 + 0.42 * min(1.0, x) ** 2         # noqa: E731
    return (lambda ready, rates: full(sum(rates.values()) / most)), tuple((n, full(n / top)) for n in range(1, math.ceil(top) + 1))


def slow_arm(arm, c, peak, curve, watch):
    top = replace(c, cpu_factor=curve)
    worst = top.factor(top.pods_for(c.demand(peak), 1.0, MAX_PODS))      # one figure for every number of pods: what the busiest moment shows
    one = replace(c, cpu_seconds={r: v * worst for r, v in c.cpu_seconds.items()})
    if arm.startswith("on_rate"):
        name, _, fill = arm.partition(" at ")
        make = {"on_rate, single-pod target": lambda f: (on_rate(c, f), None), "on_rate, target reset": lambda f: (on_rate(one, f), None),
                "on_rate, target reset, top-up": lambda f: with_top_up(on_rate(one, f), one),
                "on_rate, target reset, launch pods and top-up": lambda f: with_top_up(rate_with_launch_pods(one, peak, f), one)}[name]
        return make(float(fill or 0.75))
    k = {"single-pod costs": c, "slowdown measured half as large": replace(c, cpu_factor=stronger(curve, 0.5)),
         "slowdown measured half as large again": replace(c, cpu_factor=stronger(curve, 1.5))}.get(arm, top)
    guess = {"30% too few users expected": 0.7, "30% too many users expected": 1.3}.get(arm, 1.0)
    p = DayZeroPolicy.seeded(k, {r: v * guess for r, v in peak.items()}, limits=ReplicaLimits(n_max=MAX_PODS), trust=1.0 if arm == "plans for all expected users" else 0.8,
                             **({"crowd": Crowd({r: v * guess * 0.8 for r, v in peak.items()}, damping_seconds=4.0, usual=0.0)} if arm == "no request weights" else {}))
    if arm == "work per pod follows the pods there are":
        p.costs = k
    k = p.costs
    alarm, most = arm != "no alarm for full pods", p.most_cores / k.pod_cores

    def decide(t, rates, n):        # as on the cluster, a new reading of the pods' CPU comes every 15 s
        drowning = alarm and round(t) % 15 == 0 and watch["settled"] and watch["use"] > 0.95 and watch["size"] > most - 0.01
        return p.decide(t, rates, n, drowning=drowning)["pods"]

    # `waiting` is real work here; on the cluster requests are counted and priced the same way.
    return decide, lambda t, rates, waiting, ready: p.top_up.size(t, k.demand(rates) * max(1.0, p._growth) * k.factor(ready), waiting, ready, k)


SLOW_FILLS = 0.65, 0.7, 0.8, 0.85, 0.9, 0.95
OURS = ("ours", "work per pod follows the pods there are", "single-pod costs", "slowdown measured half as large", "slowdown measured half as large again", "30% too few users expected",
        "30% too many users expected", "plans for all expected users", "no alarm for full pods", "extra CPU worth half as much", "no request weights")
RATES = "on_rate, single-pod target", "on_rate, target reset"
WITH_OURS = "on_rate, target reset, launch pods and top-up"
AT_OUR_CPU = RATES[1], "on_rate, target reset, top-up", WITH_OURS
SLOW_ARMS = (*RATES, *OURS, *(f"{a} at {f}" for a in AT_OUR_CPU for f in SLOW_FILLS), *AT_OUR_CPU[1:])
WORLDS = "no slowdown", "own pods", "shared machine"


def slow_job(args):
    name, boot, world, arm, file, seed, each = args
    got = []
    for k, (share, services, series) in enumerate(plan_traffic(name, random.Random(seed), file, each)):
        peak = {a: 200 * s for a, s in share.items()}
        full = [(float(t), dict.fromkeys(share, 0.0)) for t in range(-60, 1, 5)] + series
        one = []
        for i, c in enumerate(services):
            c, watch = replace(c, startup_seconds=float(boot), top_up=1.0 if (k + i) % 3 == 0 else 2.0), {"use": 0.0, "size": 1.0, "settled": False}
            real, curve = worlds(c, peak, world) if world != "no slowdown" else (None, ((1, 1.0),))
            decide, top_up = slow_arm(arm, c, peak, curve, watch)
            one.append(run(full, c, decide, boot + 1, max(1.0, 2.5 * max(c.cpu_seconds.values()) / c.pod_cores), watch=watch, top_up=top_up,
                           slowdown=real, think=3.0, worth=0.5 if arm == "extra CPU worth half as much" else 1.0))
        got.append([sum(x) for x in zip(*one)])
    return [st.mean(x) for x in zip(*got)]


def slowdown(file="slowdown.json", sets=None, out="slowdown-test.json"):
    sets = sets or SLOW_SETS
    jobs = [(s, b, w, a, file, *sets[s]) for w in WORLDS for s in sets for b in BOOTS for a in SLOW_ARMS]
    with Pool() as pool:
        rows = [{"world": w, "set": f"{s}, pods start in {b} s", "arm": a, "cpu": round(r[0], 1), "late": round(r[1], 2)}
                for (s, b, w, a, *_), r in zip(jobs, pool.map(slow_job, jobs, chunksize=1))]
    if out:
        (HERE / out).write_text(json.dumps(rows, indent=1))
    report_slowdown(rows)


def report_slowdown(rows):
    met, longer = {}, {}
    for world, name in dict.fromkeys((r["world"], r["set"]) for r in rows):
        at = {r["arm"]: (r["cpu"], r["late"]) for r in rows if (r["world"], r["set"]) == (world, name)}
        best = min(RATES, key=lambda a: at[a][1])
        cpu0, late0 = at[best]
        print(f"{world}; {name}: {best} is late {late0:.0f} s, CPU {cpu0:.0f}")
        for arm in OURS:
            cpu, late = at[arm]
            ok = late <= 0.7 * late0 and late <= late0 - 10 and cpu <= 1.1 * cpu0
            met.setdefault((world, arm), []).append(ok)
            print(f"  {arm:39s} late {late:4.0f} ({late / late0 - 1:+.0%}), CPU {cpu / cpu0 - 1:+.1%} {'meets' if ok else 'MISSES'} the rule")
        for arm in AT_OUR_CPU:
            line = sorted(v for a, v in at.items() if a.partition(" at ")[0] == arm)
            same = next((l0 + (l1 - l0) * (at["ours"][0] - c0) / (c1 - c0) for (c0, l0), (c1, l1) in zip(line, line[1:]) if c0 <= at["ours"][0] <= c1), None)
            longer.setdefault((world, arm), []).append(None if same is None else same / at["ours"][1] - 1)
            print(f"  {arm} at our CPU: " + ("out of range" if same is None else f"late {same:.0f}, {same / at['ours'][1] - 1:+.0%} against ours"))
    for (world, arm), x in met.items():
        print(f"{world}; {arm}: meets the rule on {sum(x)} of {len(x)}")
    for (world, arm), x in longer.items():
        known = [v for v in x if v is not None]
        print(f"{world}; {arm}, at our CPU: " + (f"late {st.mean(known):+.0%} against ours, over {len(known)} sets" if known else "never comparable"))


def plan():
    fills = 0.55, 0.65, 0.75, 0.85, 0.95, 1.0
    jobs = [(s, b, a, f) for s in PLAN_SETS for b in BOOTS for a in PLAN_ARMS for f in ((CHOSEN,) if "too" in a else fills)]
    with Pool() as pool:
        rows = [{"set": f"{s}, pods start in {b} s", "arm": a, "fill": f, "cpu": r[0], "late": r[1]}
                for (s, b, a, f), r in zip(jobs, pool.map(plan_job, jobs, chunksize=1))]
    (HERE / "plan.json").write_text(json.dumps([{**r, "cpu": round(r["cpu"], 1), "late": round(r["late"], 2)} for r in rows], indent=1))
    for name in dict.fromkeys(r["set"] for r in rows):
        at = {(r["arm"], r["fill"]): r for r in rows if r["set"] == name}
        rate, ours = at["on_rate", 0.75], at["planned", CHOSEN]
        ok = ours["late"] <= 0.7 * rate["late"] and ours["late"] <= rate["late"] - 10 and ours["cpu"] <= 1.1 * rate["cpu"]
        print(f"{name}: {'PASS' if ok else 'FAIL'}: late {ours['late']:.0f} s against {rate['late']:.0f} ({ours['late'] / rate['late'] - 1:+.0%}), "
              f"CPU {ours['cpu']:.0f} against {rate['cpu']:.0f} ({ours['cpu'] / rate['cpu'] - 1:+.1%})")
        for a in PLAN_ARMS:
            if "too" in a:
                print(f"    {a}: late {at[a, CHOSEN]['late']:.0f} s, CPU {at[a, CHOSEN]['cpu'] / rate['cpu'] - 1:+.1%}")
            elif a != "planned":
                x = late_at(rows, name, a, ours["cpu"])
                print(f"    at our CPU, {a}: " + ("out of range" if x is None else f"{x:.0f} s; ours {ours['late'] / x - 1:+.0%}"))


def held_out():
    p = patterns()
    compare({"new apps' traffic": (2, p["new"][5:], 5), "older apps' traffic": (3, p["old"], 4)}, HERE / "held-out.json")
    judge(json.loads((HERE / "held-out.json").read_text()))


def tuning():
    p = patterns()
    compare({"shop": (0, None, 0), "made-up apps": (1, p["new"][:5], 8)}, HERE / "tuning.json")
    judge(json.loads((HERE / "tuning.json").read_text()))


if __name__ == "__main__":
    {"check": check, "tuning": tuning, "held-out": held_out, "learning": learning, "rules": rules, "plan": plan, "last": last, "next": next_test, "final": final, "slowdown": slowdown}[sys.argv[1]]()
