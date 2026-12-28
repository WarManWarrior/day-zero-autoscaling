"""The pilot's first launch again, with traffic shaped by real apps (docs/REAL_TRAFFIC.md). Nothing is tuned again.

usage: nohup python3 real_launch.py >> real-launch/log.txt 2>&1 &     (from this folder, cluster and KEDA running, both app images built)
       python3 real_launch.py judge                                    (only when all 25 runs are done)
Run it before round2.py, which changes the tuned settings. Safe to restart: finished runs are never repeated.
"""
import json
import random
import re
import sys
from pathlib import Path

import campaign
import judge
import traces

ROOT = Path("real-launch")
APPS = [1, 2, 3, 4, 5]                                    # traces/launch-<n>.json: every autoscaler gets each one once
COMPARED = len(APPS) * len(campaign.ARMS)


def settings_unchanged(pilot):
    """The settings in autoscalers/ must still be the ones the pilot froze."""
    for arm, (pattern, file, _) in campaign.settings(pilot).items():
        now = re.search(pattern, Path(f"autoscalers/{arm}/{file}").read_text(), re.M)
        if not now or not now[0].endswith(str(pilot["chosen"][arm])):
            raise SystemExit(f"STOPPED: {arm} no longer has the pilot's setting {pilot['chosen'][arm]}")


def prepare(state):
    """The pilot's capacities and noise runs, and an order drawn before the first run."""
    if "order" in state:
        return
    pilot = json.loads(Path("prep.json").read_text())
    settings_unchanged(pilot)
    rng, order = random.Random(20261229), []
    for app in APPS:
        block = [["trace", arm, app] for arm in campaign.ARMS]
        rng.shuffle(block)
        order += block
    state.update(capacity=pilot["capacity"], peak=traces.PEAK, noise={f"pilot-{k}": v for k, v in pilot["noise"].items()}, order=order)
    (ROOT / "runs").mkdir(parents=True, exist_ok=True)
    (ROOT / "runs/capacity.json").write_text(json.dumps(campaign.judge_capacity(state)))
    campaign.save(state)
    campaign.sh("git", "add", str(campaign.STATE), str(ROOT / "runs/capacity.json"))
    campaign.sh("git", "commit", "-m", "Real-traffic first launch: fix the run order before the first run\n\nMade by real_launch.py.")


def verdict():
    done = len(list((ROOT / "runs").glob("*/*/*/done")))
    if done < COMPARED:
        raise SystemExit(f"{COMPARED - done} runs are still to be done; no comparison before then")
    for scale in (0.95, 1.05):
        judge.main(ROOT / "runs", title=f"Not the verdict: if capacities were {scale:.2f} times those measured", scale=scale, situations=["trace"], zero_ties=True)
    result = judge.main(ROOT / "runs", title="By the pilot's rule", situations=["trace"], zero_ties=True)
    print("\nREAL TRAFFIC:", "PASS" if result == "PASS" else "FAIL")            # a near miss gets no extra runs here


def main():
    state = campaign.load_state()
    if sys.argv[1:] == ["judge"]:
        return verdict()
    ROOT.mkdir(exist_ok=True)
    prepare(state)
    campaign.noise(state, [1])                 # is the laptop as fast as when the capacities were measured?
    for n, (sit, arm, app) in enumerate(state["order"]):
        campaign.run(ROOT / "runs", sit, arm, app, traces.PEAK, rest=120)
        campaign.say(f"REAL TRAFFIC {n + 1} of {COMPARED} done")
    campaign.say("ALL RUNS DONE. Next: python3 real_launch.py judge. A last noise check follows")
    campaign.noise(state, [2])


if __name__ == "__main__":
    campaign.ROOT, campaign.STATE = ROOT, ROOT / "prep.json"
    main()
