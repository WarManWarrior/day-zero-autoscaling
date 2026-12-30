# Simulation (not evidence)
Used to choose settings before spending hours on a cluster. **Nothing here is a result about a real system.** Our method is the real code
from `pilot/controllers/day_zero.py`; the cluster, the ordinary autoscaler and most of the applications are made up.

| Command | What it does |
| --- | --- |
| `simulate.py check` | Replays the shop's 10 real runs of our method with and without forecast, and compares the CPU |
| `simulate.py tuning` | The data the settings were chosen on |
| `simulate.py held-out` | The comparison fixed below |
| `simulate.py rules` | Ways of combining CPU and memory |
| `simulate.py learning` | Not simulated: cost learning tested on CPU readings from the pilot's 25 real first launches |

**What it leaves out.** Services don't slow each other down or wait for each other, costs are known exactly, every pod takes the same time to
start, and callers don't come back after giving up. "Late" is the time work waits longer than a limit; it isn't the shop study's "poor
service". `on_rate` is an ideal version of the HPA on request rate: it knows what the average request costs at every moment.

**Data.** `patterns.json` holds 32 ten-minute traffic patterns made from the Azure Functions trace of 2021, as in `pilot/traces.py`: 17 from
applications in their first ten minutes and 15 from established ones. They are scaled to 600 users. A made-up application has 4-14 actions with
random shares, 3-10 services, and requests that differ in cost by up to 1,000 times.

## Fixed before the held-out run (30 December 2026)
The settings were chosen on the shop's saved traffic and on 40 made-up applications with the first 5 patterns. About 400 combinations were
tried. Of those using at most 5% more CPU than `on_rate` on both, the ones with the least late time were within about 4% of each other, so the
simplest was taken: `DayZeroPolicy.steady`, filling pods to 85%.

The held-out run uses the other 12 new applications' patterns and the 15 from established ones, with new made-up applications (seeds 2 and 3).
It is run once with these settings, whatever comes out:
- **The fix passes** if, on both sets, `steady` at 0.85 is late at least 30% less than `on_rate` at 0.75 with at most 10% more CPU. These are
  the study's limits.
- **The forecast helps** if, on both sets, `steady` is late at least 10% less than the same method without a forecast at the same CPU. The
  latter's fill target is varied to find that point.

One slip to disclose: before this was written, `simulate.py rules` was run once on the 12 held-out patterns. It showed our method's own late time
there, not the comparison, and no setting was changed afterwards. That command now uses the first 5 patterns.
