# Pilot results (27-28 December 2026)

**The pilot failed its success rule.** Our method passed at first launch and failed after the costlier release. The rule needs both.

50 runs: five autoscalers, two situations, five paired seeds each. All of them used the small one-service test app in
`pilot/app` and traffic from our own load generator. None used the 12-service [shop](../shop/README.md) or real traffic records. The rule and settings were committed before the first run
([`b3131a6`](https://github.com/WarManWarrior/day-zero-autoscaling/commit/b3131a6a17466ca445457512d519a86b4aad4bf1)). No run was rejected or
repeated. The verdict comes from `pilot/judge.py`, and a separately written calculation from the raw files gave the same
seconds and CPU figures for every autoscaler.

## First launch: pass
| Autoscaler | Seconds short, of 600 | CPU set aside (core-s) | p95 response | Failed requests |
| --- | --- | --- | --- | --- |
| **Ours** | **9.8** | 1,422 | 4 ms | 0.07% |
| Ours without the forecast (not in the rule) | 27.4 | 1,420 | 133 ms | 0.51% |
| HPA on request rate (best competitor) | 49.8 | 1,400 | 942 ms | 1.44% |
| Prophet | 117.2 | 1,842 | 1,067 ms | 5.61% |
| HPA on CPU | 131.2 | 1,318 | 1,072 ms | 6.46% |

Against the best competitor, ours was short for 80% (40 s) less time, used 1.02 times its CPU, and won 5 of 5 pairs.

![Every first launch, second by second](../pilot/results/graphs/over-time-launch.png)

## Costlier release: fail
| Autoscaler | Seconds short, of 600 | CPU set aside (core-s) | p95 response | Failed requests |
| --- | --- | --- | --- | --- |
| Ours without the forecast (not in the rule) | 15.6 | 2,594 | 54 ms | 0.00% |
| Prophet (best competitor) | 41.6 | 3,367 | 639 ms | 0.70% |
| HPA on CPU | 102.6 | 2,781 | 1,101 ms | 2.15% |
| **Ours** | **423.0** | 2,245 | 919 ms | 1.63% |
| HPA on request rate | 585.4 | 1,549 | 1,167 ms | 19.02% |

Ours was short for 381 s longer than Prophet and won 1 of 5 pairs.

![Every release, second by second](../pilot/results/graphs/over-time-release.png)

**Why it failed.** In four of five runs, ours spent most of the test on 7 pods when 8 were needed. This was
[predicted before the pilot](PLAN.md#prediction-recorded-before-the-first-pilot-run-27-december-2026-about-1210-india-time). Costs were
measured on one pod, but a v2 pod carries 248 requests/s alone and 175 when eight run together. The method doesn't know that and
never corrects itself. Seed 1 settled on 8 pods and was short for only 12 s.

**What the version without the forecast shows.** It uses the same measured costs but was tuned to leave more spare room (fill
target 0.65 instead of 0.75), so it asked for 8 or 9 pods. That points to too little spare room, not the
forecast, as the cause of the failure. The two versions differ in both settings, so the pilot doesn't separate the effects. It isn't a
fallback winner either: it was never the method being judged, and with capacity taken as 5% lower its time short rises from 16 s to 209 s.

## Checks
| Check | Result |
| --- | --- |
| Six identical runs before and after the pilot (limit 10%) | Pass: 6.7% in p95, 5.4% in CPU per request. Both rose slowly over time |
| Verdict with capacities 5% lower | Same: launch pass (61% less, 33 s), release fail |
| Verdict with capacities 5% higher | Same: launch pass (83% less, 39 s), release fail |
| Every release run really served v2 | Yes |
| Errors in the autoscalers' logs, rejected runs, dropped load | None |
| Pods that couldn't be placed at once | One scheduling warning in each of two release runs of `reactive_costs`, about 4 s after the release. The wait wasn't measured |
| Other programs using the laptop | One 10-second sample above 8% (9.5%), during a `reactive_costs` run |
| **Load generator kept apart from the app** | **Failed before the pilot:** about +11 to +13% p95 and +9 to +10% CPU, limit 5%. [Why it went ahead](PLAN.md#departure-from-the-protocol-recorded-before-the-first-pilot-run-27-december-2026) |

## What this does and doesn't support
- It supports going on with first launch as the main claim, and changing the method before testing releases again.
- Five pairs support a decision, not a claim in the paper. The smallest p-value five pairs can give is 0.031, which is what
  each first-launch comparison gave, before any correction for making several comparisons.
- It is one synthetic app on one laptop with one load shape. It doesn't cover several services, memory, falling traffic or real traces.
- Prophet here is recreated from the base paper's text. This is **not** a win over ProSmart HPA.
- HPA on request rate kept the target tuned on v1, as planned. Someone who retuned it for v2 would do better at the release.

## Next
The [second round](PLAN.md#second-round-after-the-pilot-agreed-by-the-owner-27-december-2026) measures costs with several copies
running together and adds a check against live CPU. Its rule and settings are written down before any run, and its results
are reported separately from these.

## Files
Every run has a page in [`pilot/results/`](../pilot/results/README.md), and `runs.csv` there opens as a spreadsheet. Raw data is in `pilot/runs/`.
To repeat the verdict: `cd pilot && python3 judge.py runs`.
