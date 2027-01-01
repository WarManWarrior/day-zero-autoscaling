"""SIMULATION, not evidence. Single requests in line for a service, replaying what users asked for in the shop's practice runs (patterns 6 to 9).

  python3 simulation/clumps.py        compares ways to decide how much CPU running pods get (docs/STRESS_AND_CLUMPS.md)

The number of pods is the one the cluster had. Only the CPU of each pod is decided anew, every second, and works one second later. The logs count
requests every 5 s; inside those 5 s they come at random moments, so clumps appear as they do with real users.
"""
import csv
import json
import math
import random
import statistics as st
import sys
from collections import Counter, deque
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pilot/controllers"), str(ROOT / "shop/study"), str(ROOT / "simulation")]
from day_zero import TopUp  # noqa: E402

RUNS = [ROOT / f"shop/study/trials/{s}-{n}/seeded-2.00-pattern-{p}" for s, ps in (("seeded", (6, 7)), ("prophet", (8, 9))) for n in (1, 2) for p in ps]
COSTS = json.loads((ROOT / "shop/study/costs.json").read_text())
# CPU a request really took in these runs, against the costs file (median over 40 saved runs)
REAL = {"accounts": 0.96, "photos": 0.79, "reports": 0.51, "storefront": 0.77, "recommendations": 0.94}
AT_ONCE = {"accounts": 4, "photos": 2, "reports": 2, "storefront": 64, "recommendations": 8}     # shop/manifests.py
LIMIT = {"photos": 5.0, "reports": 5.0}                 # seconds after which the load generator counts a request as poor; 1 s for the others
DT = 0.025                                               # Linux gives a pod its CPU every 0.1 s; one request uses at most one processor


def patience(c):
    """Seconds a user accepts: 1 s, or 2.5 times what the heaviest request takes alone."""
    return max(1.0, 2.5 * max(c["cpu_seconds"].values()) / c["pod_cores"])


class Rule(TopUp):
    """drain: clear waiting work in this many seconds. usual: requests being worked on as usual don't count as waiting. clump: also keep this many standard deviations of random arrivals free."""

    def __init__(self, drain=2.0, clump=0.0, window=1.0, usual=False):
        super().__init__(drain_seconds=drain)
        self.clump, self.window, self.usual = clump, window, usual

    def size_for(self, now, rates, waiting, ready, cost, pod, most):
        asked = sum(v * cost[r] for r, v in rates.items())
        spread = math.sqrt(sum(v * cost[r] ** 2 for r, v in rates.items()) / self.window)
        # waiting: {kind: requests not yet answered}
        waiting = sum(cost[r] * max(0.0, k - (rates.get(r, 0.0) * cost[r] / pod if self.usual else 0.0)) for r, k in waiting.items())
        need = (asked + self.clump * spread + waiting / self.drain_seconds) / (ready * pod)
        times = max(1.0, min(self.most, most, math.ceil(need / self.step - 1e-9) * self.step))
        self._asked = [(t, x) for t, x in self._asked if now - t < self.keep_seconds] + [(now, times)]
        return max(x for _, x in self._asked)


RULES = {
    "no top-up": None,
    "now: waiting work cleared in 2 s": lambda w: Rule(),
    "cleared in 1 s": lambda w: Rule(1.0),
    "cleared in 0.5 s": lambda w: Rule(0.5),
    "cleared in half the accepted wait": lambda w: Rule(w / 2),
    "the same, without what is being worked on": lambda w: Rule(w / 2, usual=True),
    "cleared in a quarter of it": lambda w: Rule(w / 4),
    "room for clumps, 1 sd": lambda w: Rule(2.0, 1.0, w),
    "room for clumps, 2 sd": lambda w: Rule(2.0, 2.0, w),
    "half the accepted wait + 1 sd": lambda w: Rule(w / 2, 1.0, w),
    "half the accepted wait + 2 sd": lambda w: Rule(w / 2, 2.0, w),
}


def one(args):
    run, service, rule, seed = args
    rng, c = random.Random(f"{run.name}{service}{seed}"), COSTS[service]
    began = float((run / "start.txt").read_text())
    log = [json.loads(x) for x in (run / "scaler.log").read_text().splitlines() if x.startswith("{")]
    log = [x for x in log if x["service"] == service and x["event"] == "decision" and -10 < x["time"] - began < 605]
    pods = {int(float(r["epoch"]) - began): max(1, int(r[f"{service}_ready"])) for r in csv.DictReader((run / "pods.csv").open())}
    cost, real = {r: v for r, v in c["cpu_seconds"].items() if v > 1e-6}, REAL.get(service, 1.0)
    arrivals = []
    for a, b in zip(log, log[1:]):
        for r in cost:
            arrivals += [(a["time"] - began + rng.random() * (b["time"] - a["time"]), r) for _ in range(round(b["rates"].get(r, 0) * (b["time"] - a["time"])))]
    arrivals = deque(sorted(arrivals))
    wait, rule, pod, most = patience(c), RULES[rule], c["pod_cores"], min(2.0, 1 / c["pod_cores"])
    rule = rule and rule(wait)
    line, working, sizes, seen, held, bins, took = deque(), [[]], [1.0, 1.0], deque(), 0.0, {}, []
    limit, limit_s = AT_ONCE[service], LIMIT.get(service, 1.0)
    for i in range(int(600 / DT)):
        t = i * DT
        n = pods.get(int(t)) or pods.get(int(t) - 1) or 1
        while arrivals and arrivals[0][0] <= t:
            when, r = arrivals.popleft()
            line.append([when, r, cost[r] * real])
            seen.append((when, r))
        if i % 40 == 0:
            while seen and seen[0][0] < t - 5:
                seen.popleft()
            if rule:
                rates = {}
                for _, r in seen:
                    rates[r] = rates.get(r, 0) + 0.2
                sizes.append(rule.size_for(t, rates, Counter(x[1] for x in [*line, *(x for w in working for x in w)]), n, cost, pod, most))
            else:
                sizes.append(1.0)
            held += n * pod * (max(sizes[-2:]) - 1)
        # A pod works on a few requests at once (`at once`, HAProxy's limit) and shares its CPU among them; the others wait in line.
        working += [[] for _ in range(n - len(working))]
        for gone in working[n:]:
            line.extendleft(gone)
        working = working[:n]
        for pod_work in sorted(working, key=len):
            while line and len(pod_work) < limit:
                pod_work.append(line.popleft())
        budgets = [0.1 * pod * sizes[-2]] * n if i % 4 == 0 else (budgets + [0.1 * pod] * n)[:n]
        for k, pod_work in enumerate(working):
            left = start = min(budgets[k], DT * (1 if service == "storefront" else len(pod_work)))
            while pod_work and left > 1e-12:
                share = min(left / len(pod_work), min(x[2] for x in pod_work))
                for x in pod_work:
                    x[2] -= share
                left -= share * len(pod_work)
                for x in [x for x in pod_work if x[2] <= 1e-12]:
                    pod_work.remove(x)
                    took.append((x[0], t + DT - x[0]))
            budgets[k] -= start - left
    for when, seconds in took:
        b = bins.setdefault(int(when // 5), [0, 0])
        b[0] += 1
        b[1] += seconds > limit_s
    poor = 5 * sum(late >= 2 and late > 0.05 * sent for sent, late in bins.values())
    return poor, held, sorted(s for _, s in took)


def main(seeds=6):
    services = ["accounts", "photos", "reports", "storefront", "recommendations"]
    jobs = [(run, s, r, k) for r in RULES for s in services for run in RUNS for k in range(seeds)]
    with Pool() as pool:
        rows = dict(zip(jobs, pool.map(one, jobs, chunksize=8)))
    for run in RUNS[:4]:
        real = json.loads((run / "k6-summary.json").read_text())["metrics"]["http_req_duration{action:login}"]["values"]
        took = sorted(x for k in range(seeds) for x in rows[run, "accounts", "now: waiting work cleared in 2 s", k][2])
        print(f"{run.parent.name} {run.name[-9:]}: sign-ins, simulated and real (s): " + ", ".join(
            f"{n} {took[int(q * len(took))]:.2f} {real[k] / 1000:.2f}" for n, k, q in (("median", "med", 0.5), ("p95", "p(95)", 0.95), ("p99", "p(99)", 0.99))))
    print("SIMULATION. Poor seconds / extra core-seconds per run")
    print(f"{'':42s}" + "".join(f"{s:>18s}" for s in services) + f"{'all: extra CPU':>18s}")
    for r in RULES:
        got = {s: [st.mean(rows[run, s, r, k][i] for run in RUNS for k in range(seeds)) for i in (0, 1)] for s in services}
        print(f"{r:42s}" + "".join(f"{p:8.1f} /{c:7.0f} " for p, c in got.values()) + f"{sum(c for _, c in got.values()):14.0f}")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
