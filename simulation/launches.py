"""Traffic for the test in docs/STRESS_AND_CLUMPS.md: first ten minutes of new apps in the Azure Functions trace of 2019, from the 6th busiest on.

  python3 simulation/launches.py FOLDER       FOLDER: the unpacked trace. The five busiest are patterns 11 to 15 of the judged runs and are left out
The trace counts calls a minute. Within a minute the line is straight, made as uneven as the 2021 trace's 5-second counts (ROUGH, from windows used before).
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "shop/study"), str(ROOT / "pilot")]
import judged  # noqa: E402

ROUGH = [0.0] * 12 + [0.11, 0.17, 0.21, 0.26, 0.29, 0.39, 0.42, 0.44, 0.45, 0.45, 0.47, 0.49, 0.5, 0.5, 0.52, 0.54, 0.56, 0.57, 0.6, 0.61, 0.65, 1.27, 1.37, 1.65, 1.88]
BUSY, OTHER = 20, 50


def bins(shape, rng):
    rough, out = rng.choice(ROUGH), []
    for i in range(120):
        at = (i - 5.5) / 12
        k = min(8, max(0, int(at)))
        line = shape[k] + (shape[k + 1] - shape[k]) * min(1.0, max(0.0, at - k))
        out.append(round(line / 12 * (rng.gammavariate(1 / rough**2, rough**2) if rough else 1.0), 3))
    return out


if __name__ == "__main__":
    rows = judged.launches(judged.web_calls(Path(sys.argv[1]) / f"invocations_per_function_md.anon.d{d:02d}.csv") for d in range(1, judged.DAYS + 1))
    rows = [r for r in rows[len(judged.PATTERNS):]][:BUSY + OTHER]
    used = {json.loads((ROOT / f"shop/study/patterns/launch-{p}.json").read_text())["app"] for p in judged.PATTERNS}
    assert not used & {r[0][:8] for r in rows}
    judged.save(zip(judged.tune.AGAIN_PATTERNS, rows))          # the two busiest of them are also the next practice traffic (docs/PRACTICE_AGAIN.md)
    rng = random.Random(20270101)
    (ROOT / "simulation/launches.json").write_text(json.dumps([{"set": "busy apps" if i < BUSY else "other apps", "app": app[:8], "start": first, "calls": sum(shape),
                                                                "bins": bins(shape, rng)} for i, (app, first, shape) in enumerate(rows)]))
    print(len(rows), "launches; calls in the first ten minutes:", [sum(r[2]) for r in rows])
