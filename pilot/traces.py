"""Turn the first minutes of real apps in Microsoft's public Azure Functions trace into load for our app. Standard library only.

usage: python3 traces.py AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt        (from this folder; writes traces/launch-1.json to -5.json)
Source: https://github.com/Azure/AzurePublicDataset, "Azure Functions Invocation Trace 2021", CC-BY. Cite Zhang et al., "Faster and
Cheaper Serverless Computing on Harvested Resources", SOSP 2021. Unpack the .rar with RARLAB's unrar; other tools may cut the file short.

The rule, fixed before any run:
1. An app counts as new if it is first seen at least a day into the two weeks. Earlier ones may have been running already.
2. Take the five new apps with the most calls in their first 10 minutes, starting at the first call.
3. A call arrives at its end time minus its duration. Average over 30 s, join the middles with straight lines, and scale the busiest
   30 s to the pilot's peak, which stands for the base paper's 600 users sending 2.2 requests/s each. Arrivals don't wait for replies.
What stays ours: the app, the request mix and the scale. Only the shape over time is real. Microsoft changed the timestamps, by how much it
doesn't say, and an app first seen in the trace may have existed before it.
"""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

DAY, WINDOW, BIN, STEP, APPS, PEAK = 86400, 600, 30, 5, 5, 1339
SHA256 = "d56368ef194baa8d418304bd2f87cca67668ced0d117bd89ad4ef3cf836457d2"


def new_apps(calls):
    """calls: (app, end, duration). Returns [(app, first call, calls in each 30 s)], most calls first."""
    starts = defaultdict(list)
    for app, end, duration in calls:
        starts[app].append(float(end) - float(duration))
    found = []
    for app, times in starts.items():
        first, bins = min(times), [0] * (WINDOW // BIN)
        if first >= DAY:
            for t in times:
                if t < first + WINDOW:
                    bins[int((t - first) // BIN)] += 1
            found.append((app, first, bins))
    return sorted(found, key=lambda a: (-sum(a[2]), a[0]))


def knots(bins, peak=PEAK, width=BIN):
    """[second, requests/s] every 5 s. Before the first middle it rises from zero, as in our generated launch."""
    points = [(0, 0), *((width * (i + 0.5), n * peak / max(bins)) for i, n in enumerate(bins)), (WINDOW, bins[-1] * peak / max(bins))]
    out, i = [], 0
    for t in range(0, WINDOW + 1, STEP):
        while t > points[i + 1][0]:
            i += 1
        (t0, r0), (t1, r1) = points[i], points[i + 1]
        out.append([t, round(r0 + (r1 - r0) * (t - t0) / (t1 - t0))])
    return out


def main():
    source = Path(sys.argv[1])
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA256:
        raise SystemExit("this isn't the whole file that the loads were made from")
    with source.open() as f:
        chosen = new_apps((r["app"], r["end_timestamp"], r["duration"]) for r in csv.DictReader(f))[:APPS]
    for i, (app, first, bins) in enumerate(chosen, 1):
        Path(f"traces/launch-{i}.json").write_text(json.dumps(
            {"app": app, "first_call_second": round(first, 3), "calls_per_30_s": bins, "times_real_rate": round(PEAK / (max(bins) / BIN)),
             "knots": knots(bins)}) + "\n")
        print(i, app[:8], sum(bins), "calls in 10 minutes, scaled", round(PEAK / (max(bins) / BIN)), "times")


if __name__ == "__main__":
    main()
