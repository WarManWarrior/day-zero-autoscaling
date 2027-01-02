# Handover

What someone needs to take this project over. Last updated 2 January 2027 (India time).

## In short
Autoscalers that forecast need a service's history. A new service has none, and a release that makes requests costlier
makes the old history misleading. This project tests whether measuring each request's CPU cost **before** release lets an
autoscaler work well from the first minutes.

The base paper is Ahmad et al., *Journal of Systems & Software* 225 (2025) 112390,
[doi 10.1016/j.jss.2025.112390](https://doi.org/10.1016/j.jss.2025.112390).

**State:** the newest method **passed** its judged test on the 12-service shop (90 runs, 1 and 2 January 2027): 5 s of poor service in ten minutes against 60 s for Prophet, the best competitor, with 18% less CPU. Most of that comes with the borrowed CPU top-up. Kubernetes by request rate with the same top-up is level with ours, and ours without it is worse than Prophet
([results](../pilot/results/judged-shop/README.md), [design](JUDGED_SHOP.md)). Two earlier tests, described next, failed.

The pilot is finished and failed its rule. Our method clearly won at first launch (9.8 s short of capacity, against 49.8 s
for the best competitor) and lost after the costlier release (423 s against 41.6 s), where it ran one pod too few. This was
predicted beforehand. [`RESULTS.md`](RESULTS.md) has the numbers, checks and limits. The second round's design and code are ready, and nothing has been run.

On the 12-service shop, at first launch only and with 600 users following real Azure patterns, our method had 11 s of poor service against 30 s for the best competitor, but set aside 21% more CPU where the rule allows 10%. It failed that rule as well
([results](../pilot/results/real-traffic-shop/README.md)).

Since then the method has been changed to spend less CPU, to learn costs from live CPU and to count memory, in a way that isn't tied to any application
([`CPU_FIX.md`](CPU_FIX.md)). In tuning trials on the shop (30-31 December) the CPU fell by 25%
but service got worse. After a correction, our method without its forecast was level with the best competitors, and the forecast didn't help. These are trials, not results
([shop](../pilot/results/shop-tuning-trials/README.md), [Train Ticket](../pilot/results/train-ticket-check/README.md)).

The newest version is `DayZeroPolicy.seeded` ([`NOVELTY.md`](NOVELTY.md)), after the owner made novelty the main goal. One forecast is seeded before launch (expected users, their mix of requests, request costs, start-up time) and corrected by live
traffic (more users, the real mix, its own misses). The CPU top-up of `elastic` ([`METHOD_SEARCH.md`](METHOD_SEARCH.md), needs Kubernetes 1.35) stays as a borrowed, credited helper; `top_up=False` switches it off. Only simulated: without the
top-up it failed its test, with it it passed on all six sets. A [third test](SLOWDOWN.md) with users who wait and pods that slow each other down passed in all 18 cases, but showed three limits: a wrong number of expected users still breaks the
rule when pods start slowly; Kubernetes given our launch pods and top-up is level or better when the whole machine slows down or pods take 40 s to start; and the request weights save only about 2% CPU. So in simulation the contribution is the preparation before launch. On the shop our launch pods are one per service, the same as plain Kubernetes, so the cluster hasn't tested that; there the borrowed top-up does most of the work.
Twelve practice runs on the shop followed ([outcome](../pilot/results/shop-practice-runs/README.md), [plan](PRACTICE_RUNS.md)): 21 s of poor service against 54 s for Kubernetes by request rate and 28 s for Prophet, so the pass mark was missed. Twelve more [beside Prophet](PRACTICE_PROPHET.md) on new patterns met it: no poor service against 41 s for Prophet and 36 s for Kubernetes by request rate, with 6% less and 6% more CPU ([outcome](../pilot/results/shop-prophet-runs/README.md)). They don't show how much of that is the borrowed CPU top-up. The [judged runs](JUDGED_SHOP.md) came later. [`LITERATURE_SEARCH.md`](LITERATURE_SEARCH.md) has the systematic search. Older versions (`planned`, `elastic`) stay in the code, unused.

**Changed on 1 January 2027** ([STRESS_AND_CLUMPS.md](STRESS_AND_CLUMPS.md)): waiting requests get CPU sooner, the trend became a weighted average of simple guesses, spare room is 2.5 times the average miss, and cost learning no longer adds up noise. Live machine stress was tried and left out. [New practice runs](../pilot/results/shop-again-runs/README.md) the same day met their [pass mark](PRACTICE_AGAIN.md): 5 s of poor service against 61 s for Kubernetes by request rate and 65 s for Prophet, with 4.5% more and 10% less CPU. The judged runs followed on 1 and 2 January and passed. Still open then: what our own part adds beyond the top-up.

**Changed on 2 January 2027** ([NEW_IDEAS.md](NEW_IDEAS.md)): the newest method is `DayZeroPolicy.on_time`, without the top-up. It asks for enough pods that few requests wait too long, averaged over the crowds its forecast and the forecast's own misses allow. It can start without a number of users. In simulation it had 62 to 73% less poor service than Kubernetes at the same CPU, and its forecast saved a third. The queueing formula in it isn't shown to help, and the simulator flatters us. Nothing of it has run on a cluster. [OWN_PART.md](OWN_PART.md) has the plan: a practice session and 90 judged runs on the shop, then Train Ticket. The owner gives the start times.

## Where things are
| Path | Contents |
| --- | --- |
| `docs/PLAN.md` | Research question, design, the fixed success rule, next steps |
| `docs/RESULTS.md` | The pilot's results, checks and limits |
| `docs/BASE_PAPER.md` | The base paper's method, experiment, results and gaps |
| `docs/FINDINGS.md` | What is known about CloudForge, including its weaknesses |
| `pilot/README.md` | How to set up and run the pilot, and what has been checked |
| `pilot/controllers/` | The autoscalers written for this project |
| `pilot/campaign.py` | Runs every stage of the pilot unattended |
| `docs/REAL_TRAFFIC.md`, `shop/study/` | First launch of the 12-service shop with 600 users shaped by real Azure apps: its design and rule, and the program that runs it. Results go in `pilot/results/real-traffic-shop/`. `pilot/real_launch.py` is the backup on the small app |
| `docs/SECOND_ROUND.md`, `pilot/round2.py` | The second round: its design and rule, and the program that runs it. Its data goes in `pilot/round2/` |
| `shop/` | A 12-service online shop for the main study. `shop/README.md` has its design, request costs and limits |
| `pilot/results/` | Every run in order with a page each, and the graphs. Rebuilt by `summarise.py` and `plot.py` |
| `docs/TRIALS.md`, `shop/study/tune.py` | Trial runs from 30 December that choose settings on the shop: plan, rule and program |
| `docs/CPU_FIX.md`, `simulation/` | The changes of 30 December and the simulation that chose their settings. Not evidence |
| `docs/NOVELTY.md`, `docs/LITERATURE_SEARCH.md` | What is new, what may be claimed, and the search behind it |
| `docs/SLOWDOWN.md` | The newest version of the method: what was questioned, what changed, its simulated test |
| `docs/STRESS_AND_CLUMPS.md`, `docs/PRACTICE_AGAIN.md` | The changes of 1 January with their simulated test, and the practice runs they need |
| `docs/NEW_IDEAS.md`, `simulation/waits.py` | The ideas of 2 January that failed, the method without the CPU top-up, its simulated test |
| `docs/OWN_PART.md` | The next two tests: design and rule. Nothing has run |
| `docs/JUDGED_SHOP.md`, `shop/study/judged.py`, `judged_plot.py` | The judged runs of 1 and 2 January: design and rule, program, graphs. Results in `pilot/results/judged-shop/`, raw data in `shop/study/judged/` |
| `docs/PRACTICE_RUNS.md`, `shop/study/capacity.py` | Laptop session of 31 December: plan, pass mark and the measuring program |
| `docs/SECOND_APP.md`, `second-app/` | The second application, Train Ticket: why, whether it fits, and a script to try it |
| `prior/` | Earlier simulations. Not evidence |
| `CLAUDE.md` | The research rules |

Documents outside the repository (these need access from the owner):
- [Pilot protocol](https://claude.ai/artifact/E7oqecjgSoDxzREgDFe45V): the reasoning behind the design
- [Comparison with the base paper and 20 journal papers](https://claude.ai/artifact/QAeLFiKzUnomaQckL8ZfAk), including an
  architecture comparison
- [Check of whether the idea is already published](https://claude.ai/artifact/5NPN288f1E32qRAP7Anuqq)
- [Test of the base paper's published code](https://claude.ai/artifact/EnP6xvPgLNH2xUgWdgw9Wr)

## Architecture of the pilot
```mermaid
flowchart LR
  subgraph before[Before release]
    SB[CloudForge sandbox<br/>runs each route 5 times] --> C[costs/v1.json, v2.json<br/>CPU-seconds per request]
  end
  subgraph load[Load processors 10-13]
    K6[k6<br/>planned request rate]
    DZ[ours / reactive_costs<br/>day_zero.py]
    PR[prophet<br/>prophet_scaler.py]
  end
  subgraph cluster[k3d cluster, processors 0-9]
    HA[HAProxy<br/>counts arrivals per route] --> APP[App pods, 1 to 12<br/>0.5 CPU each]
    MS[metrics-server<br/>pod CPU, about 15 s] 
    PM[Prometheus and KEDA]
    HPA[Kubernetes HPA]
    APP --> MS
    HA --> PM --> HPA
    MS --> HPA
  end
  K6 --> HA
  C --> DZ
  HA -- every 5 s --> DZ
  MS --> PR
  DZ -- sets pod count --> APP
  PR -- sets pod count --> APP
  HPA -- sets pod count --> APP
  APP -- pod states, every second --> REC[recorder.py]
  K6 -- planned rate --> J[judge.py]
  REC --> J
  CAP[Fixed-pod load tests<br/>capacity.json] --> J
```
Only one autoscaler runs at a time. The judge uses the planned rate, the pod states and separate load tests. It uses no
autoscaler's own readings.

### Our method (`day_zero.py`)
Every 5 seconds:
1. Read HAProxy's count of arriving requests for each route, including those still queued.
2. Demand in cores = sum over routes of arrival rate x measured CPU-seconds per request.
3. If demand rose by more than 15% of its current level since the last reading, project that growth over the pod start-up
   time plus 5 s. Otherwise use demand as it is.
4. Pods = demand / (cores a pod can use x fill target), within shared limits: 1 to 12 pods, no change within 10%, and 60 s
   before removing any.
5. Update the start-up time as real pods become ready.

At a release it loads the new version's costs and re-prices the previous reading, so a costlier release is not mistaken for
growing traffic.

Two additions for the second round are off unless asked for, and the pilot didn't have them: costs that rise with the number of pods
(`cpu_factor` in the costs file), and `--live-check`, which raises the costs when live CPU shows they are too low.

Three more were added on 30 December, also off unless asked for: `--steady`, `--learn-costs`, and memory in the costs file
([`CPU_FIX.md`](CPU_FIX.md)).

`reactive_costs` is the same program without step 3. At the same fill target, the difference between the two would be the value
of the forecast. The pilot tuned them to different targets (0.75 and 0.65), so its results don't separate the two effects.

### What it is compared with
- **HPA on CPU:** the Kubernetes default approach.
- **HPA on request rate:** the toughest simple competitor. Its target is tuned on v1 and kept after the release.
- **Prophet:** forecasts total CPU use, recreated from the base paper's text. It is **not** ProSmart HPA, whose published code
  did not run in our test and has no licence. It leaves out ProSmart's sharing of capacity between services.

### How the method differs from the base paper
| | Base paper (ProSmart HPA) | This project |
| --- | --- | --- |
| Signal | CPU use, which stops rising when pods are full | Arriving requests x measured cost |
| Needs | Data from the service already running | A sandbox measurement before release |
| Forecast | Prophet, 22 trained models | Short projection of current growth |
| After a costlier release | Paper does not discuss it | Loads costs measured for the new version |
| Several services | Yes, and shares capacity between them | One service only |
| Tested on | AWS, 11 services | Local cluster, one synthetic app. Then a 12-service shop at first launch, one autoscaler per service |

## Closest prior work
- **Ursa** (HPCA 2024, [arXiv 2401.02920](https://arxiv.org/abs/2401.02920)) is the closest. It profiles services before
  managing them, re-profiles only the ones that changed, and then scales reactively. It is a conference paper, so it is
  outside the set of 20 journal papers, but the paper must cite it.
- ***Launch-Aware Predictive Autoscaling*** (Liberte Journal 13(12), 2025) also prepares pods before a known launch, so that isn't new. It learns from past peaks and says itself that a service with few of them gives too little
  signal. It reports no measurements. Cite it ([comparison](NOVELTY.md#the-closest-by-title-launch-aware-predictive-autoscaling)).
- ***Panorama*** (ASE 2026, arXiv 2612.13727), read in full: it needs hours of traffic to train and doesn't discuss a first launch, so the claim stands ([comparison](NOVELTY.md#checked-and-further-away-panorama)).
- US patent 11,663,505 B2, *Estimating performance and required resources from shift-left analysis* (IBM, 2023): **read in full**. Predicts CPU per API call before release and weights services by call
  frequency, so neither is new on its own. No expected users, traffic forecast or live autoscaling ([comparison](NOVELTY.md#the-closest-on-measuring-before-release-an-ibm-patent)). Cite it.
- Neither the base paper nor any of the 20 journal papers was found to test this combination at first launch and after a
  costlier release. That came from a targeted search, not a systematic review.
- CEMA, Cdascaler, μOpt and Osman et al. were read only as abstracts. So was DeepScaling's journal version, whose details
  come from the 2022 conference version. Read them in full before citing details.

## How a result is decided
The rule was confirmed on 26 December 2026, before any run, and is written in `docs/PLAN.md`. In both situations (first launch
and a costlier release), our method must be short of capacity for at least 30% and 10 seconds less than the best
competitor, use at most 10% more CPU, and win all 5 paired runs. `pilot/judge.py` applies it. Do not change the rule, the
analysis or the tuned settings after seeing results. A miss is reported as a miss, and any redesign is a new, separately
labelled round.

## Running it
Follow `pilot/README.md`. `campaign.py` then does the load tests, sandbox costs, interference and noise checks, Prophet's
history, tuning, the settings commit and the 50 pilot runs. It can be restarted, never repeats a finished run, and stops
with a line starting `STOPPED` if a check fails. Expect roughly 28 hours of machine time.

A finished run's folder holds the planned load, pod states, CPU readings, queue and latency over time, the autoscaler's
decisions, its settings, and versions. Broken runs are kept in `pilot/discarded/`.

The test machine has 16 processor threads and 16 GB of memory. Docker needs 14 processors and about 11 GB. CloudForge's
sandbox needs cgroup v2 and a Linux Docker engine; it refuses Docker Desktop's Windows endpoint.

## Known limits
- One synthetic app, one computer, one start-up time (about 15 s) and one load shape.
- On Windows, keeping the load generator off the cluster's processors works only partly. The check of
  this failed (about 10% against a 5% limit). `docs/PLAN.md` records why the pilot goes ahead.
- The laptop must be left unused during runs. Identical runs differed by up to 37% while it was in use.
- Pods slow each other down on one computer. Costs are measured on one pod, so the method can ask for too few. This
  made it fail the release half of the pilot, as predicted; `docs/PLAN.md` has the arithmetic.
- The pilot doesn't test falling traffic, memory or several services.
- The forecast covers only about the first 33 s of a steady ramp. Its 15% threshold was chosen with a simulation.
- In the runs so far, route costs were never corrected from live traffic. If the sandbox is wrong, so is the scaling.
- CPU readings arrive about every 15 s, which handicaps the two CPU-based autoscalers. That is how Kubernetes works, and
  the paper should say so.
- A pilot pass supports going on to the main study. It does not support a claim in the paper.

## Decisions so far
| Decision | Why |
| --- | --- |
| Do the study here; add the method to CloudForge only once there are results | Keeps CloudForge stable |
| Recreate Prophet from the paper instead of using its code | The code did not run and has no licence |
| Add `reactive_costs` | Separates the value of measuring from the value of forecasting |
| First launch is the main claim; the costlier release is a smaller second test | The idea is clearest where there is no history |
| Keep our tuned setting although we predict it fails at the release | Changing it now would be choosing the answer |
| Repeat only the competitors' disturbed tuning runs | Any harm from the disturbance then falls on our method |
| Keep the 15% growth rule over 5 s in the pilot | Longer windows used more CPU for no gain in simulation. The CPU fix uses two readings of 5 s, because rare heavy requests need it |
| No weights for the metrics; the scarcer resource decides | Weights left services short in simulation (`CPU_FIX.md`) |
| Train Ticket as the second application | Heavy, many routes, not a shop (`SECOND_APP.md`) |
| Give up on a queued request after 1 s | Otherwise a slow autoscaler exhausts the load generator and its run is discarded |

## What comes next
`docs/PLAN.md` has the full version of each step.
1. When the owner says so, short trial runs of the changed method on the shop and on Train Ticket (`second-app/README.md`).
2. A separately reported second round: costs measured with several pods running together, and a check against live CPU. Its rule,
   seeds and settings are in `docs/SECOND_ROUND.md`, and `pilot/round2.py` runs it.
3. Extend the method to several services and to memory. `shop/study/` runs one copy of the pilot's autoscaler per service of the
   [test shop](../shop/README.md), untuned and for CPU only.
4. The main study: the base paper's 600 users, a replayed real traffic trace, falling traffic, an Ursa-style competitor and
   Smart HPA, with at least 10 runs per case. Its deciding measures are fixed in writing first. Claiming to beat ProSmart HPA
   needs several services, a recreated sharing step and the base paper's own CPU measures.
