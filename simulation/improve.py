"""SIMULATION, not evidence. The owner's ideas of 1 January 2027: live machine stress, quicker extra CPU for waiting work, a better forecast.

  python3 simulation/improve.py choose FILE...      on traffic used before, to choose settings
  python3 simulation/improve.py test                once, on traffic nothing has used (docs/STRESS_AND_CLUMPS.md)
Everything else is as in simulate.py's third test, and the cluster's cost learning is now simulated too.
"""
import json
import random
import statistics as st
import sys
from dataclasses import dataclass, field, replace
from multiprocessing import Pool
from pathlib import Path

import simulate as s
from day_zero import CostLearner, Crowd, DayZeroPolicy, Misses, ReplicaLimits, TopUp

HERE, MAX = Path(__file__).resolve().parent, s.MAX_PODS
real_curve = lambda x: 1 + 0.42 * min(1.3, max(0.0, x)) ** 2         # noqa: E731  how much longer a request takes when the machine is this busy


@dataclass
class Stress:
    """Share of the machine in use -> how many times its CPU alone a request takes. Measured before release, corrected live by least squares."""
    measured: float                 # the slowdown a test before release found on a full machine: 0.42 means 42% more
    outside: float = 0.0            # share of the machine used by others
    top: float = field(init=False)
    below: float = 0.5              # how much the test before release counts

    def __post_init__(self):
        self.top = self.measured * self.below

    def at(self, busy):
        return 1 + max(0.0, self.top / self.below) * min(1.3, max(0.0, busy)) ** 2

    def observe(self, busy, own, ratio):
        """ratio: CPU used for each core-second asked for, priced for an idle machine."""
        self.outside, x = max(0.0, busy - own), busy**2
        self.top, self.below = 0.97 * self.top + x * (ratio - 1), 0.97 * self.below + x * x


def policy(o, c, peak, curve_times, watch, rng, clock):
    """o: options by name"""
    guess = {r: v * o.get("guess", 1.0) for r, v in peak.items()}
    planned = {r: v * 0.8 for r, v in guess.items()}
    top = max(1.0, c.pods_for(c.demand(peak), 1.0, MAX))
    measured = 0.42 * curve_times
    curve = tuple((n, 1 + measured * min(1.0, n / top) ** 2) for n in range(1, int(top) + 2)) if measured else ((1, 1.0),)
    wrong = o.get("wrong", 1.0)         # half of the requests measured at this share of what they really cost
    k = replace(c, cpu_factor=curve, cpu_seconds={r: v * (wrong if i % 2 else 1.0) for i, (r, v) in enumerate(sorted(c.cpu_seconds.items()))})
    first = o.get("first", 0.08)
    p = DayZeroPolicy.seeded(k, guess, top_up=o.get("top_up", True), limits=ReplicaLimits(n_max=MAX),
                             crowd=Crowd(planned, damping_seconds=o.get("trend", 4.0) or 1e-9, weigh=o.get("weigh", False)),
                             misses=Misses(times=o.get("times", 2.0 if o.get("top_up", True) else 3.5), first=first, memory_seconds=o.get("memory", 120.0)),
                             learner=CostLearner(low=o.get("low", 1.0), whole=o.get("whole", False)) if o.get("learn", True) else None, lean=o.get("lean", False), outgrow=o.get("outgrow", 0.1))
    if p.top_up:
        p.top_up = TopUp(hurry=o.get("hurry", 0.0))
    if o.get("fixed") is not None:          # a constant spare room instead of the forecast
        p.misses = None
        lead = c.startup_seconds + 5
        p.plan = replace(p.plan, rise=o["fixed"] / lead)
        p.crowd.damping_seconds, p.crowd.weigh = 1e-9, False
    most, stress = sum(peak.values()), Stress(measured) if o.get("stress") else None
    full = p.most_cores / c.pod_cores if p.top_up else 1.0
    last, base = [0.0, None], p.costs

    def decide(t, rates, n):
        clock[0] = t
        own = sum(rates.values()) / most
        drowning = False
        if round(t) % 15 == 0 and watch.get("settled") is not None:
            drowning = watch["settled"] and watch["use"] > 0.95 and watch["size"] > full - 0.01
            priced = c.demand(rates)
            if watch["settled"] and watch["use"] < 0.95 and priced > 0.1 * c.pod_cores:
                used = watch["use"] * n * c.pod_cores * watch["size"] * rng.gauss(1, 0.05)
                if stress:
                    busy = own + clock[1](t)
                    stress.observe(busy, own, used / priced)
                    live = replace(c, cpu_factor=((1, stress.at(busy)),))
                else:
                    live = p.costs
                if p.learner:
                    p.learner.learn(rates, used, n, live)
            elif stress:
                stress.outside = clock[1](t)
        if stress:
            # as busy as the busiest moment planned for (or as it is now), and others on the machine
            share = own if o["stress"] == "now" else max(own, o.get("planned", 0.8) * o.get("guess", 1.0))
            factor = (real_curve(share + clock[1](t)) if watch["real"] else 1.0) if o.get("oracle") else stress.at(share + stress.outside)
            if o["stress"] == "more":           # never less than planned before release
                factor = max(factor, base.factor(n))
            p.costs = replace(base, cpu_factor=((1, factor),))
        return p.decide(t, rates, n, drowning=drowning)["pods"]

    def top_up(t, rates, waiting, ready):
        return p.top_up.size(t, p.prices.demand(rates) * max(1.0, p._growth) * p.costs.factor(ready), waiting, ready, p.costs)
    return decide, top_up if p.top_up else None


NOW = {}
ARMS = {"now": NOW, **{f"hurry {h}": {"hurry": h} for h in (0.25, 0.5)},
        "stress": {"stress": True},
        **{f"weigh x{x}": {"weigh": True, "times": x} for x in (1.5, 2.0, 2.5, 3.0)},
        "no trend": {"trend": 0}, **{f"no trend x{x}": {"trend": 0, "times": x} for x in (1.5, 2.5)},
        **{f"now x{x}": {"times": x} for x in (1.5, 2.5, 3.0)},
        **{f"no forecast {x}": {"fixed": x} for x in (0.05, 0.1, 0.15, 0.2, 0.3)},
        "outgrow 25%": {"outgrow": 0.25}}
H = {"hurry": 0.5}
SECOND = {"now": NOW, "no learning": {"learn": False}, "learning from 0.7": {"low": 0.7}, "no learning, hurry": {**H, "learn": False},
          **{f"best guess {n}x{x}": {**H, "learn": False, "weigh": True, "times": x, **o} for x in (2.0, 2.5, 3.0, 3.5) for n, o in (("", {}), ("lean ", {"lean": True}))},
          **{f"no trend, x{x}": {**H, "learn": False, "trend": 0, "times": x} for x in (2.5, 3.0)},
          **{f"no forecast {x}": {**H, "learn": False, "fixed": x} for x in (0.2, 0.3, 0.4)},
          "stress": {**H, "learn": False, "stress": True}, "best guess x3, stress": {**H, "learn": False, "weigh": True, "times": 3.0, "stress": True}}
B = {**H, "learn": False, "weigh": True, "times": 3.0, "lean": True}
THIRD = {"chosen": B, "chosen x2.5": {**B, "times": 2.5}, "chosen x3.5": {**B, "times": 3.5}, "chosen, learning": {**B, "learn": True},
         **{f"stress {w}": {**B, "stress": w} for w in ("peak", "now", "more")},
         **{f"perfect stress {w}": {**B, "stress": w, "oracle": True} for w in ("peak", "now", "more")}}
FOURTH = {f"users x{g}, {n}": {**B, "guess": g, **o} for g in (0.5, 0.75, 1.0, 1.5)
          for n, o in (("never corrected", {"outgrow": 1e-9 - 1}), ("now", {}), ("25%", {"outgrow": 0.25}), ("50%", {"outgrow": 0.5}))}
FIFTH = {**{f"chosen x{x}": {**B, "times": x} for x in (2.0, 3.0, 4.0)},
         **{f"{n} stress, room x{x}": {**B, "stress": "peak", "planned": 1.0, "times": x, **o} for n, o in (("perfect", {"oracle": True}), ("read", {})) for x in (2.0, 3.0, 4.0, 5.0)}}
C = {**B, "times": 2.5}
SIXTH = {f"{n}, {m}": {**C, **o, **w} for m, w in (("costs right", {}), ("half at 0.6", {"wrong": 0.6}), ("half at 0.4", {"wrong": 0.4}))
         for n, o in (("no learning", {}), ("learning", {"learn": True}), ("learning as a whole", {"learn": True, "low": 0.5, "whole": True}))}
N = {**H, "weigh": True, "lean": True, "low": 0.5, "whole": True}
SEVENTH = {"before": NOW, **{f"new x{x}": {**N, "times": x} for x in (1.5, 2.0, 2.5)}, **{f"new, no forecast {x}": {**N, "fixed": x} for x in (0.1, 0.15, 0.2, 0.25, 0.3)},
           "before, alone": {"top_up": False}, **{f"new alone x{x}": {**N, "top_up": False, "times": x} for x in (2.5, 3.5)},
           **{f"new alone, no forecast {x}": {**N, "top_up": False, "fixed": x} for x in (0.2, 0.3, 0.4)}}
TEST = {"before": NOW, **{f"new x{x}": {**N, "times": x} for x in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0)}, "new, 2 s boost": {**N, "times": 2.5, "hurry": 0.0},
        "new, old trend": {**N, "times": 2.5, "weigh": False}, **{f"no forecast {x}": {**N, "fixed": x} for x in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4)},
        **{f"stress x{x}": {**N, "times": x, "stress": "peak", "planned": 1.0} for x in (1.5, 2.5)}, "perfect stress x2.5": {**N, "times": 2.5, "stress": "peak", "planned": 1.0, "oracle": True},
        **{f"alone x{x}": {**N, "top_up": False, "times": x} for x in (2.5, 3.5, 4.5)}, **{f"alone, no forecast {x}": {**N, "top_up": False, "fixed": x} for x in (0.15, 0.2, 0.3, 0.4)},
        **{f"users x{g}": {**N, "times": 2.5, "guess": g} for g in (0.7, 1.3)}}
SETS = {"seventh": SEVENTH, "sixth": SIXTH, "fifth": FIFTH, "first": ARMS, "second": SECOND, "third": THIRD, "fourth": FOURTH}
# (slowdown really there, as a test before release would find it, others on the machine)
WORLDS = {"no slowdown": (False, 0.0, False), "machine": (True, 1.0, False), "machine, half measured": (True, 0.5, False), "machine, half as much again": (True, 1.5, False), "machine, others too": (True, 1.0, True)}
CASES = [(w, b) for w in WORLDS for b in (5, 15, 40)]


def job(args):
    world, boot, arm, options, file, seed, each, every = args
    slow, times, others = WORLDS[world]
    got = []
    for name in ("busy apps", "other apps"):
        for k, (share, services, series) in enumerate(s.plan_traffic(name, random.Random(seed), file, each)):
            if k % every:
                continue
            peak = {a: 200 * x for a, x in share.items()}
            begins = random.Random(k).uniform(60, 300)
            outside = (lambda t: 0.4 if begins < t < begins + 240 else 0.0) if others else (lambda t: 0.0)
            full = [(float(t), dict.fromkeys(share, 0.0)) for t in range(-60, 1, 5)] + series
            one = []
            for i, c in enumerate(services):
                c, watch, clock = replace(c, startup_seconds=float(boot), top_up=1.0 if (k + i) % 3 == 0 else 2.0), {"real": slow, "use": 0.0, "size": 1.0, "settled": False}, [0.0, outside]
                real = (lambda ready, rates: real_curve(sum(rates.values()) / 200 + outside(clock[0]))) if slow else None
                if arm.startswith("on_rate"):           # its target comes from pods under full load
                    worst = replace(c, cpu_seconds={r: v * (1 + 0.42 * times if slow else 1) for r, v in c.cpu_seconds.items()})
                    rate = s.on_rate(worst, options.get("fill", 0.75))
                    size = TopUp(hurry=options.get("hurry", 0.0))
                    decide, top = (lambda t, r, n: (clock.__setitem__(0, t), rate(t, r, n))[1]), (lambda t, r, w, n: size.size(t, worst.demand(r), w, n, worst)) if options.get("top_up") else None
                else:
                    decide, top = policy(options, c, peak, times if slow else 0.0, watch, random.Random(f"{k} {i}"), clock)
                one.append(s.run(full, c, decide, boot + 1, c.patience, watch=watch, top_up=top, slowdown=real, think=3.0))
            got.append((name, [sum(x) for x in zip(*one)]))
    return {name: [st.mean(x) for x in zip(*(g for n, g in got if n == name))] for name in ("busy apps", "other apps")}


RATE = {"on_rate": {"fill": 0.75}}
RATE_TOP = {f"on_rate top-up {f}": {"fill": f, "top_up": True} for f in (0.7, 0.8, 0.9)}


def table(arms, files, seed, each, every, worlds=WORLDS):
    jobs = [(w, b, a, o, f, seed, each, every) for w in worlds for b in (5, 15, 40) for a, o in arms.items() for f in files]
    with Pool() as pool:
        rows = pool.map(job, jobs, chunksize=1)
    out = {}
    for (w, b, a, _, f, *_), r in zip(jobs, rows):
        for name, (cpu, late) in r.items():
            out.setdefault((w, b, name), {}).setdefault(a, []).append((cpu, late))
    return {k: {a: tuple(st.mean(x) for x in zip(*v)) for a, v in by.items()} for k, by in out.items()}


def show(out):
    arms = list(next(iter(out.values())))
    for w in dict.fromkeys(k[0] for k in out):
        print(f"\n{w}: late s / CPU against on_rate, mean over {sum(k[0] == w for k in out)} cases; cases that meet the rule; by start-up 5, 15, 40 s")
        for a in arms:
            at = {k: v for k, v in out.items() if k[0] == w}
            ok = sum(v[a][1] <= 0.7 * v["on_rate"][1] and v[a][1] <= v["on_rate"][1] - 10 and v[a][0] <= 1.1 * v["on_rate"][0] for v in at.values())
            print(f"  {a:22s} {st.mean(v[a][1] for v in at.values()):6.1f} {st.mean(v[a][0] / v['on_rate'][0] for v in at.values()) - 1:+7.1%}  {ok}/{len(at)}  "
                  + " ".join(f"{st.mean(v[a][1] for k, v in at.items() if k[1] == b):6.1f}" for b in (5, 15, 40)))


def mean(out, arm, keep=lambda k: True):
    """(CPU against on_rate, late s), mean over the cases"""
    return st.mean(v[arm][0] / v["on_rate"][0] for k, v in out.items() if keep(k)), st.mean(v[arm][1] for k, v in out.items() if keep(k))


def at_same_cpu(out, arm, family, keep=lambda k: True):
    """How much less late time `arm` has than `family` at the same CPU: straight lines between the family's settings. None: outside their range."""
    (x, y), line = mean(out, arm, keep), sorted(mean(out, a, keep) for a in family)
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        if x0 <= x <= x1:
            return 1 - y / (y0 + (y1 - y0) * (x - x0) / (x1 - x0))


def verdicts(out):
    family = lambda start: [a for a in next(iter(out.values())) if a.startswith(start)]         # noqa: E731
    say = lambda x: "outside the range" if x is None else f"{x:+.1%}"           # noqa: E731
    new, before, slow_boost, trend = (mean(out, a) for a in ("new x2.5", "before", "new, 2 s boost", "new, old trend"))
    print(f"\n1 new against before: late {new[1] / before[1] - 1:+.1%}, CPU {new[0] - before[0]:+.1%} points")
    print(f"2 quicker boost: late {new[1] / slow_boost[1] - 1:+.1%}, CPU {new[0] - slow_boost[0]:+.1%} points")
    print(f"3 old trend instead: late {trend[1] / new[1] - 1:+.1%}, CPU {trend[0] - new[0]:+.1%} points; the old trend has {say(at_same_cpu(out, 'new, old trend', family('new x')))} less late time at the same CPU")
    for what, arm, rest in (("with the boost", "new x2.5", "no forecast"), ("without the boost", "alone x3.5", "alone, no forecast")):
        print(f"4 forecast, {what}: less late time than a fixed share at the same CPU: {say(at_same_cpu(out, arm, family(rest)))}; start-up "
              + ", ".join(f"{b} s {say(at_same_cpu(out, arm, family(rest), lambda k: k[1] == b))}" for b in (5, 15, 40)))
    for arm in ("stress x1.5", "stress x2.5", "perfect stress x2.5"):
        print(f"5 {arm}: less late time than new at the same CPU: " + ", ".join(f"{w} {say(at_same_cpu(out, arm, family('new x'), lambda k: k[0] == w))}" for w in WORLDS))
    print(f"6 against Kubernetes by request rate with our boost at the same CPU: {say(at_same_cpu(out, 'new x2.5', family('on_rate top-up')))}")


if __name__ == "__main__":
    if sys.argv[1] == "choose":
        show(table({**RATE, **RATE_TOP, **SETS[sys.argv[2]]}, sys.argv[3:], 301, 1, 2, WORLDS if sys.argv[2] not in ("fourth", "sixth") else ["machine"]))
    elif sys.argv[1] == "test":
        out = table({**RATE, **RATE_TOP, **TEST}, ["launches.json"], 401, 1, 1)
        (HERE / "stress-test.json").write_text(json.dumps([{"world": w, "boot": b, "set": n, "arms": v} for (w, b, n), v in out.items()], indent=1) + "\n")
        show(out)
        verdicts(out)
    elif sys.argv[1] == "verdicts":
        verdicts({(r["world"], r["boot"], r["set"]): r["arms"] for r in json.loads((HERE / "stress-test.json").read_text())})
