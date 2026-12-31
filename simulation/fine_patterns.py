"""fine.json: the real number of calls every 5 s, not 30 s averages joined by straight lines. Lines are easy to predict, so they flatter a forecast.

usage: python3 fine_patterns.py AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt
Same source and licence as pilot/traces.py. For each app, up to four random ten-minute windows with at least 3,000 calls.
"""
import bisect
import collections
import csv
import json
import random
import sys
from pathlib import Path

calls = collections.defaultdict(list)
with open(sys.argv[1]) as f:
    for r in csv.DictReader(f):
        calls[r["app"]].append(float(r["end_timestamp"]) - float(r["duration"]))
for times in calls.values():
    times.sort()
rng, out = random.Random(31), []
for app in sorted(calls, key=lambda a: -len(calls[a])):
    times, found = calls[app], 0
    for _ in range(400):
        start = rng.choice(times) - rng.uniform(0, 300)
        i, j = bisect.bisect(times, start), bisect.bisect(times, start + 600)
        if j - i < 3000:
            continue
        bins = [0] * 120
        for t in times[i:j]:
            bins[min(119, int((t - start) // 5))] += 1
        out.append({"app": app[:8], "start": round(start), "calls": j - i, "bins": bins})
        found += 1
        if found == 4:
            break
(Path(__file__).parent / "fine.json").write_text("[\n" + ",\n".join(json.dumps(x) for x in out) + "\n]\n")
