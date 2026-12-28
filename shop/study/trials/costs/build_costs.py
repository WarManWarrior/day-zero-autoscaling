"""Builds costs.json. What one pod carries is the highest rate it answered in any step of sweep.csv; factor = pod_cores / (that rate x the
cost alone for the same requests). It replaced a rule that had no answer for reports, before any autoscaler ran on these costs.
The other eight services keep the factors of the 327cba0 run. sweep.csv is rounded to two decimals, so factors are good to about 2%."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import shop_study as study  # noqa: E402


def factor(steps, pod_cores):
    best = max(steps, key=lambda s: s["answered_per_s"])
    alone = best["ms_per_answered"] / 1000 / best["factor"]
    return best, pod_cores / (best["answered_per_s"] * alone)


assert abs(factor([{"answered_per_s": 100, "ms_per_answered": 4, "factor": 1.0}, {"answered_per_s": 80, "ms_per_answered": 6, "factor": 1.5}], 0.5)[1] - 1.25) < 1e-9

if __name__ == "__main__":
    rows = [{k: v if k == "service" else float(v) for k, v in r.items()} for r in csv.DictReader((HERE / "sweep.csv").open())]
    alone = json.loads((HERE / "costs-alone.json").read_text())
    factors = {s: c["loaded_factor"] for s, c in json.loads((HERE / "costs-255-users.json").read_text()).items()}
    for service in dict.fromkeys(r["service"] for r in rows):
        step, factors[service] = factor([r for r in rows if r["service"] == service], alone[service]["pod_cores"])
        print(f"{service}: most answered {step['answered_per_s']}/s with {step['users']:.0f} users")
    costs = {s: study.correct(c, factors[s]) for s, c in alone.items()}
    for path in (HERE / "costs-final.json", study.COSTS):
        path.write_text(json.dumps(costs, indent=1))
    for s, c in costs.items():
        print(f"{s:16s} factor {c['loaded_factor']:5.2f}  own {1000 * c['cpu_per_own_request']:8.2f} ms  hpa_rate target {study.rate_target(c):7.2f}/s")
