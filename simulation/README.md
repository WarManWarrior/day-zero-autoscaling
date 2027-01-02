# Simulation (not evidence)
Used to choose settings before spending hours on a cluster. **Nothing here is a result about a real system.** Our method is the real code
from `pilot/controllers/day_zero.py`; the cluster, the ordinary autoscaler and most of the applications are made up.

| Command | What it does |
| --- | --- |
| `simulate.py check` | Replays the shop's 10 real runs of our method with and without forecast, and compares the CPU |
| `simulate.py tuning` | The data the settings were chosen on |
| `simulate.py held-out` | The comparison fixed below |
| `simulate.py rules` | Ways of combining CPU and memory |
| `simulate.py plan` | The launch plan with frequency weights and look-ahead: rule and outcome in [LAUNCH_PLAN.md](../docs/LAUNCH_PLAN.md). `plot_plan.py` draws it |
| `simulate.py last` | The method with more CPU for running pods: rule and outcome in [METHOD_SEARCH.md](../docs/METHOD_SEARCH.md). `plot_last.py` draws it |
| `simulate.py next`, `simulate.py final` | The forecast seeded before launch, without and with the CPU top-up: rules and outcomes in [NOVELTY.md](../docs/NOVELTY.md). `plot_last.py final` draws the second |
| `simulate.py slowdown` | The same with less work per pod, 80% of the expected users and users who wait: rule and outcome in [SLOWDOWN.md](../docs/SLOWDOWN.md). `plot_slowdown.py` draws it |
| `improve.py test`, `clumps.py`, `launches.py` | Live machine stress, a quicker boost and a new forecast; the shop's requests replayed one by one; the traffic. Rule and outcome in [STRESS_AND_CLUMPS.md](../docs/STRESS_AND_CLUMPS.md). `plot_stress.py` draws it |

The tests before `improve.py` ran the method as it was at the commits they name. It has changed since, so running them again gives other numbers.
| `simulate.py learning` | Not simulated: cost learning tested on CPU readings from the pilot's 25 real first launches |

**What it leaves out.** Services don't wait for each other, and only `slowdown` has pods that slow each other down and users who wait for replies. Costs are known exactly, every pod takes the same time to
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

## What came out (30 December 2026)
![CPU against late time](cpu-against-late.png)

| | `on_rate` 75% | Ours before the fix, 75% | Ours after, 85% | Limits |
| --- | --- | --- | --- | --- |
| New apps' traffic: CPU (core-s) / late (s) | 3,376 / 224 | 5,054 / 81 | 3,761 / 138 | **fails**: late -39%, CPU +11.4% |
| Older apps' traffic | 3,938 / 216 | 5,739 / 89 | 4,282 / 134 | passes: late -38%, CPU +8.7% |
| *Shop's saved traffic (tuned on)* | 3,946 / 28 | 4,936 / 5 | 4,054 / 6 | late -78%, CPU +2.7% |
| *Made-up apps (tuned on)* | 3,230 / 179 | 4,418 / 43 | 3,360 / 105 | late -41%, CPU +4.0% |

- **The fix fails its own test, narrowly.** The extra CPU fell from about 50% to about 11% and 9%, and one of the two is over 10%.
- **The forecast fails too.** At equal CPU it saved 1% of late time on one held-out set and 11% on the other, where both had to reach 10%.
- **Emptier pods explain part of any win.** At equal CPU ours was late 9% and 23% less than `on_rate`, not 39% and 38%.
- The sets the settings were chosen on look better than the held-out ones, as expected. The held-out ones are the ones to believe.

**Rules for combining signals** (`rules`; 40 made-up applications, first 5 patterns, memory given random costs):

| Rule | CPU (core-s) | Short of CPU or memory (s) |
| --- | --- | --- |
| The scarcer resource decides (built) | 5,358 | 140 |
| The same, plus a pod whenever requests are slow | 5,751 | 126 |
| Weights that adapt, starting equal | 5,245 | 176 |
| Equal weights | 4,557 | 526 |
| CPU only | 4,278 | 546 |

**Cost learning** (`learning`, real CPU readings from the pilot): costs measured before release predicted the CPU of the 25 first launches 29.8%
wrong on average. Costs learned during the run were 5.1% wrong. The first prediction of each run, before anything was learned, isn't counted.

`own_part.py` (2 January 2027): where a test could show what our own part adds beyond the CPU top-up, with the measured costs of the shop and Train Ticket. Output in `own-part.txt`; used by [`docs/OWN_PART.md`](../docs/OWN_PART.md).
It belongs to the first version of that plan.

`waits.py` (2 January 2027): single requests in the shop, Train Ticket and made-up applications, for the method without the CPU top-up ([`docs/NEW_IDEAS.md`](../docs/NEW_IDEAS.md)). `waits-try.txt`: launches used before. `waits.json`: 70 new ones, **now used up**. `waits-test.txt`, `.json`, `.png`: the final test. `waits-tickets.txt`: Train Ticket.
