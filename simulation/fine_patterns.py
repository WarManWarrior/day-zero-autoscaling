"""The real number of calls every 5 s, not 30 s averages joined by straight lines. Lines are easy to predict, so they flatter a forecast.

usage: python3 fine_patterns.py AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt
Same source and licence as pilot/traces.py. Writes ten-minute windows that start at random times, at most four for each app:
- fine.json: of apps with at least 3,000 calls in the window. Settings were chosen on these
- fresh.json: other windows of the same apps, and windows with 1,000 to 3,000 calls of other apps. None starts in an app's first 20 minutes,
  because those are the patterns kept for judged cluster runs. Counts of the smaller apps are averaged over 15 s.
- last.json: as fresh.json, but from 2,000 and 700 calls, because few busy windows were left. None overlaps another or one in fine.json or fresh.json.
- next.json: as last.json, from 1,000 and 400 calls. None overlaps any of the above.
- final.json: as next.json, from 1,000 and 300 calls and up to eight for each app. None overlaps any of the above.
- slowdown.json: as final.json, from 700 and 200 calls. None overlaps any of the above.
"""
import bisect
import collections
import csv
import json
import random
import sys
from pathlib import Path


def windows(calls, rng, least, most=float("inf"), after=0.0, smooth=False, used=(), each=4):
    out = []
    taken = collections.defaultdict(list)
    for x in used:
        taken[x["app"]].append(x["start"])
    for app in sorted(calls, key=lambda a: -len(calls[a])):
        times, found = calls[app], 0
        for _ in range(400):
            start = rng.choice(times) - rng.uniform(0, 300)
            i, j = bisect.bisect(times, start), bisect.bisect(times, start + 600)
            if not least <= j - i < most or (after and start < times[0] + after):
                continue
            if any(abs(start - t) < 601 for t in taken[app[:8]]):
                continue
            bins = [0] * 120
            for t in times[i:j]:
                bins[min(119, int((t - start) // 5))] += 1
            if smooth:
                bins = [round(sum(bins[max(0, k - 1):k + 2]) / len(bins[max(0, k - 1):k + 2]), 1) for k in range(120)]
            if used:
                taken[app[:8]].append(start)
            out.append({"app": app[:8], "start": round(start), "calls": j - i, "bins": bins})
            found += 1
            if found == each:
                break
    return out


def main():
    calls = collections.defaultdict(list)
    with open(sys.argv[1]) as f:
        for r in csv.DictReader(f):
            calls[r["app"]].append(float(r["end_timestamp"]) - float(r["duration"]))
    for times in calls.values():
        times.sort()
    fine = windows(calls, random.Random(31), 3000)
    busy = {x["app"] for x in fine}
    again = windows({a: t for a, t in calls.items() if a[:8] in busy}, random.Random(71), 3000, after=1200)
    others = windows({a: t for a, t in calls.items() if a[:8] not in busy}, random.Random(72), 1000, 3000, 1200, smooth=True)
    def both(busy_apps, other_apps):
        return [{"set": "busy apps", **x} for x in busy_apps] + [{"set": "other apps", **x} for x in other_apps]

    seen = fine + again + others
    last = both(windows({a: t for a, t in calls.items() if a[:8] in busy}, random.Random(73), 2000, after=1200, used=seen),
                windows({a: t for a, t in calls.items() if a[:8] not in busy}, random.Random(74), 700, 3000, 1200, smooth=True, used=seen))
    seen = seen + last
    upcoming = both(windows({a: t for a, t in calls.items() if a[:8] in busy}, random.Random(75), 1000, after=1200, used=seen, smooth=True),
                    windows({a: t for a, t in calls.items() if a[:8] not in busy}, random.Random(76), 400, 3000, 1200, smooth=True, used=seen))
    seen = seen + upcoming
    final = both(windows({a: t for a, t in calls.items() if a[:8] in busy}, random.Random(77), 1000, after=1200, used=seen, smooth=True, each=8),
                 windows({a: t for a, t in calls.items() if a[:8] not in busy}, random.Random(78), 300, 3000, 1200, smooth=True, used=seen, each=8))
    seen = seen + final
    slowdown = both(windows({a: t for a, t in calls.items() if a[:8] in busy}, random.Random(79), 700, after=1200, used=seen, smooth=True, each=8),
                    windows({a: t for a, t in calls.items() if a[:8] not in busy}, random.Random(80), 200, 3000, 1200, smooth=True, used=seen, each=8))
    for name, rows in (("fine", fine), ("fresh", both(again, others)), ("last", last), ("next", upcoming), ("final", final), ("slowdown", slowdown)):
        (Path(__file__).parent / f"{name}.json").write_text("[\n" + ",\n".join(json.dumps(x) for x in rows) + "\n]\n")
        print(name, len(rows))


if __name__ == "__main__":
    main()
