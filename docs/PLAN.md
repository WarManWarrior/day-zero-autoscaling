# Research plan

Working title: *Day-Zero Proactive Auto-Scaling for Microservices Using Source Code and Pre-Deployment Profiling*

## Claim to test
Forecasting autoscalers need a service's history. A new service has none, and a release that changes request cost
makes existing history wrong. Measuring request cost before release lets proactive scaling work from the first requests.

1. At first launch, does it reduce time short of capacity compared with autoscalers that have no history?
2. After a release that changes request cost, does it adapt faster than autoscalers trained on the old version?
3. How much history does a trained forecaster need before it matches or beats this method?

Possible extension: give each cost a confidence range and hold more spare capacity when it is wide.
Future work: sharing capacity between services at day zero.

### Scope (decided by the owner, 27 December 2026)
- **First launch is the paper's main claim** (question 1).
- **The costlier release stays as a smaller, second test** (question 2), reported whether our method wins or loses.

This doesn't touch the pilot. Its rule, fixed before any run, covers both situations, and both results will be reported.

## Method to build
Measured costs at launch; act on the first reading; forecast over measured start-up time; blend in live
measurements as they arrive; re-measure changed routes before each release.

## Autoscalers compared
1. Kubernetes HPA on CPU
2. **Kubernetes HPA on request rate**, with a hand-set target. The toughest simple competitor.
3. Smart HPA
4. Prophet-based, as in ProSmart HPA: untrained, trained, and trained on the old version
5. Ours with code-only costs
6. Ours with sandbox costs

## Situations
First launch; costlier release; cheaper release; sudden burst; the base paper's ramp then steady load.
Vary start-up time (for example 5, 15, 45 s).

### Workloads for the main study (requested by the owner, 27 December 2026)
Not used in the pilot, whose load was fixed before this. Every autoscaler gets each workload unchanged.

1. **The base paper's load:** 600 concurrent users, waiting 1-5 s between requests, 5 min ramp and 10 min sustained. About 200
   requests/s by our estimate. This is the like-for-like comparison.
2. **A real traffic shape at the same scale:** arrivals from a public trace, scaled so that average requests/s match workload 1.
   First choice is the [Azure Functions 2021 trace](https://github.com/Azure/AzurePublicDataset/blob/master/AzureFunctionsInvocationTrace2021.md)
   (CC-BY). It gives each invocation's end time and duration, so arrival times can be worked out. Its timestamps
   were modified from the originals, which the paper must mention. The 2019 Azure trace has
   counts per minute only. [Alibaba's 2022 microservice trace](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2022)
   has normalised call rates and about 2 TB of files, so it is a second choice.

The paper's conclusions must rest on real cluster runs that include workload 2, not on generated ramps alone and never on
simulation (required by the owner, 27 December 2026).

Fix the trace, the windows taken from it and the scaling before running any autoscaler. Choose windows by a written rule, not
by how a method performs on them. Simulated users who wait for replies slow down when the app is overloaded, which hides
shortages, so also replay workload 1 as a fixed arrival rate. The pilot app carries 388 requests/s on one pod, so 200
requests/s would not make it scale. The main study therefore uses two other apps:

- **The test shop** (`shop/`, [PR 2](https://github.com/WarManWarrior/day-zero-autoscaling/pull/2)): 12 HTTP services with cheap,
  CPU-heavy and memory-heavy requests. By costs measured in a cloud container, its mixed actions need about 3.2 cores at 200
  requests/s, so it does have to scale. 600 users with enough room to scale is untested, and costs must be measured again on
  the study's machine. We chose how often each action happens, so fix those shares before any autoscaler runs, and report the
  cheap and heavy mixes too.
- **Online Boutique, unchanged:** the only app whose numbers can be set beside the base paper's. It uses gRPC between services,
  as far as we know, which our method does not yet read.

`shop/load.js` has the 600 waiting users and a fixed rate. With `PATTERN`, the number of users follows one of the
Azure patterns in `pilot/traces/`.

### Falling traffic and the cost of spare pods (requested by the owner, 27 December 2026)
The pilot doesn't test this. Its traffic rises, or a release arrives, and then it stays level within about 5%. The autoscalers do remove
spare pods there, for example after our forecast has asked for too many, but the pilot can't say how they handle a real drop.

- **Traffic:** a rise, a level stretch, a fall and a quiet stretch; a short dip that comes straight back, which punishes
  removing pods too early; and the real trace, with windows that include falls.
- **Measures:** time from the fall until spare pods are gone; CPU (and later memory) held above what the traffic needs, in
  core-hours; and time short of capacity in the minutes after pods are removed.
- **Where our method stands:** all five autoscalers wait 60 s before removing pods (the Kubernetes default is 5 minutes). Ours
  uses its costs to size the smaller number of pods but has no forecast for falling traffic, so it has no obvious advantage
  yet. An idea to test: with measured start-up time and costs, it could work out how early a pod can safely go.
- **Fairness:** tune the waiting time for every autoscaler with equal care. Judge spare CPU and shortage together, since
  either one alone is easy to improve at the other's expense.
- **Saving money:** fewer pods lower the bill only where capacity is paid for by use, or when machines are removed too. Report
  core-hours as measured, and any money figure as an estimate with its prices stated.

### Cost of each request in every service (requested by the owner, 27 December 2026)
Built after the pilot is judged. The pilot's method handles one service only.

- **Measure before release:** for each request type entering the app, the CPU-seconds it uses in every service it passes
  through, including repeated calls to the same service. This gives a table of request types by services. Memory is added to
  the same table (see below).
- **Scale from it:** a service's CPU need is the sum, over request types, of the arrival rate at the entry point x that type's
  cost in that service. Every service can then be scaled from the first traffic reading at the entry point, without waiting for
  load to reach it.
- **To settle in the design:** paths that vary (caches, retries, optional calls), since the table holds an average; services
  also called from elsewhere; and measuring services together or one at a time with stand-ins for the others.
- **Check first:** at fixed pod counts, compare the need predicted for each service with the CPU it really uses. Fix the
  allowed error before the check.
- **What it doesn't cover:** it has no response-time target, so it can't see a service that is slow without using CPU. The
  comparison with Ursa includes that case and may show a loss.

### Changes our method needs for several services
Found by trying `day_zero.py` on the test shop. They are changes to the method, so none is made before the pilot is judged.
Settle all of them, and tune every competitor as carefully, before any judged run.

1. **One autoscaler per service.** `day_zero.py` stops deciding when it meets a route with no measured cost, so each copy must
   see only its own service's routes. With a throwaway filter, five services scaled.
2. **Steadier counting of rare, heavy requests.** Photos arrive about once a second, so 5-second counts jump. The method took that
   for growth and went to 7 photo pods where 4 had been enough.
3. **Demand from the entry point.** A full storefront holds back calls to the services behind it, so they see their demand late.
   The per-service costs above address this.
4. **Memory**, as described below.

### Comparison with Ursa (requested by the owner, 27 December 2026; this test design is proposed, not yet agreed)
Ursa (HPCA 2024, [arXiv 2401.02920](https://arxiv.org/abs/2401.02920)) is the closest prior work. No public code was found in
a web search, so the comparison needs an "Ursa-style" autoscaler rebuilt from the paper, and results must call it that.

- **Rebuild:** a safe CPU limit per service, a response-time target per request type split across services, and from these a
  load-per-copy limit for each service.
- **Cases:** first launch, a costlier release, a shifted request mix, and one slow service deep in the request path.
- **Measures:** time short of capacity, CPU used, and how often requests miss their response-time target. The last is not yet a
  deciding measure; settle that before any run.
- **Needed first:** a multi-service app, and our method extended with the per-service costs described above.
- `reactive_costs` is **not** a stand-in for Ursa. Both measure first and react later, but `reactive_costs` has no response-time
  targets and no view across services.

### Memory as well as CPU (decided by the owner, 27 December 2026)
**Update, 30 December 2026:** the method can now do this ([how](CPU_FIX.md#memory)). It hasn't been run on a cluster.

Our method will scale on memory as well as CPU. This is built only after the pilot has been judged; the pilot's method and runs
stay CPU-only.

- **Method:** measure each route's memory in the sandbox before release, work out the pods needed for CPU and for memory, and
  use the larger number. CloudForge's calibration already estimates memory per route. That estimate must be checked first,
  because its code-only memory ranking did poorly (0.49, see `FINDINGS.md`).
- **To settle in the design:** a request holds memory only while it runs, so need probably follows requests in progress (rate x
  duration) plus each pod's idle memory, rather than rate alone. Adding pods helps only if it lowers memory use per pod.
- **Fair comparison:** the Kubernetes HPA can also use a memory target. The CPU-based competitors get one, tuned as carefully
  as ours.
- **Measurements:** memory allocated and used, pods killed for running out of memory, and time short of memory, next to the
  CPU measures.
- **App:** the planned shop app needs both CPU-heavy and memory-heavy requests.
- The success rule for memory must be written before any main-study run.

## Measurements
Establish true demand separately, by load-testing each version at fixed replica counts.

| Measure | How | Role in the main study |
| --- | --- | --- |
| Time short of capacity | Planned load against what the ready pods can carry | Proposed to decide |
| CPU and memory allocated (core-hours, GB-hours) | Pods held x their size, over the run | Proposed to decide |
| Spare capacity after traffic falls | Core-hours held above need, time until spare pods are gone, and shortage after removing them | Supporting; could decide falling-traffic cases |
| p95 and p99 response time | k6 | Supporting |
| Failed requests | k6 | Supporting |
| Time to enough capacity | From a rise in demand until enough pods are ready | Supporting |
| Flapping | Times the pod count reverses direction, and pods added then removed within 2 minutes | Supporting |
| Memory used, and restarts for running out of memory | Kubernetes metrics and pod status | Supporting; needs its own limit |
| The base paper's CPU measures | Over- and underprovision, overutilization, and their durations | Supporting; for comparison with the paper |

Write down which measures decide, and their limits, before the main study's runs. The rest support or question that result and
can't replace it, so a good-looking measure can't be picked afterwards. Report confidence intervals and paired tests with
correction for multiple comparisons.

The pilot's rule still uses only time short of capacity and CPU. Its raw data also allows response times, failed requests, time
to enough capacity and flapping to be reported as supporting measures.

## Graphs (requested by the owner, 27 December 2026)
Every test gets graphs, drawn by a script from the saved raw files and kept in `pilot/results/`,
next to a numbered list with a page for every run. Pilot results stay hidden there until all 50 runs are finished. `pilot/plot.py` was written before
any pilot run and tried only on made-up data. It takes what counts as short from `judge.py` and stops if the two disagree.

| Test | Graphs |
| --- | --- |
| Pilot, all 50 runs | Traffic, pods needed and pods ready over time for every run, with the short seconds shaded |
| Pilot, summary | Time short and CPU for each autoscaler, one dot per run, with the success rule's limits; response times and failures separately |
| Tuning | Time short against CPU for each setting, labelled as practice |
| Load tests | What each number of pods carries ([drawn](graphs/capacity.png)) |
| Noise and interference checks | One dot per run, including the failed ones |
| Second round and main study | The same graphs, plus the traffic trace, memory, spare capacity when traffic falls, and each service of the shop |

Show every run, not only averages, and draw losses the same way as wins.

## Stages
1. **Pilot**, local Kubernetes (k3d). One app, first launch and costlier release, 5 runs each,
   autoscalers 1, 2, 4 and 6.
2. **Main study**, same lab, at least 10 runs per case, one multi-service HTTP app plus others.
3. **Confirmation**, one short cloud run. It costs money, so agree a budget first.

Keep the load generator off the cluster's CPU cores, and record noise with repeated identical runs.

## Pilot success rule (confirmed by the project owner on 2026-12-26, before any run)
At first launch **and** after the costlier release, our method must meet all three conditions against the best
competitor, meaning whichever of HPA on CPU, HPA on request rate and Prophet has the lowest average time short:

1. At least 30% less time short of capacity, and at least 10 seconds less.
2. No more than 10% extra CPU allocated over the 10 measured minutes.
3. Less time short in all 5 paired runs.

If a situation misses but shows at least 15% and 10 seconds less time short, with no more than 20% extra CPU, every
autoscaler gets 5 more seeds, once. The final test is then the same, with 9 wins out of 10. Anything else is a fail, and
the idea changes before the main study. `pilot/judge.py` applies this rule. Five runs support a go or no-go decision,
not a claim in the paper.

The pilot also runs our costs without the forecast (`reactive_costs`), to separate what measuring adds from what
forecasting adds. It is reported and does not count in the rule.

### Reported beside the verdict (written 27 December 2026, before any pilot run)
These don't change the verdict.

- **Capacity 5% lower and 5% higher.** The verdict is worked out again with every load-tested capacity scaled by 0.95 and 1.05.
  The load tests are only that precise, and the case is close: 8 v2 pods carry 1,400 requests/s, while the load can touch about
  1,406. If the verdict changes, the report says that it depends on the load tests' precision.
- **Rejected runs**, with the reason, for each autoscaler.
- **Two checks before judging:** every release run must really have served v2, and errors in each autoscaler's log are counted.
  An autoscaler that kept deciding without its forecast would pass the automatic check, so any such case is reported.
- **A known detail of the CPU measure:** the recorder counts a pod's CPU from the moment the pod exists, even before it is placed
  on a node. A release briefly runs old and new pods together, up to 24 pods or 12 cores, and the node has 10. No pod waited for a node in the 30
  tuning runs, but those had no release. Any wait in the pilot will be reported.

`judge.py` was also corrected on 27 December, before any pilot run: a result exactly on a limit now meets it. Computer rounding had
turned an exact 30% into slightly less, which could only have counted against our method. No limit changed.

### Departure from the protocol, recorded before the first pilot run (27 December 2026)
The protocol says the laptop is not good enough on its own if extra load on the load generator's processors moves the
app's p95 latency or CPU per request by more than 5%. It failed that check twice:

| Check | p95 latency | CPU per request |
| --- | --- | --- |
| First | +12.9% | +9.9% |
| Second, with more memory free | +10.8% | +8.9% |

The 5% limit is unchanged and the check counts as failed. The pilot goes ahead anyway. Claude made this decision under the
owner's instruction of 26 December to take the necessary decisions; the owner has not ruled on it specifically. The reasons:
every autoscaler gets the same single load generator, two identical runs differed by 0.1% or less, and the pilot only decides
whether to continue. The size of any remaining bias between autoscalers was not measured. Results must be reported with this
failure, and close results treated with caution. If the owner later chooses to repeat the pilot on native Linux, these runs
are set aside, not merged with the new ones. The success rule is unchanged.

### Prediction recorded before the first pilot run (27 December 2026, about 12:10 India time)
This comes from the measured costs, the fixed-pod load tests and the unmodified policy code (`prior/release_prediction.py`).
It is arithmetic, not a run. No tuning result was used, and it changes nothing about the method, tuning or rule.

| Fill target | Pods our method asks for after the release | Expected time short, of 600 s |
| --- | --- | --- |
| 0.65 | 9 | under 1 minute |
| 0.75 | 7 | nearly all of it |
| 0.85 | 7 | nearly all of it |

At the peak rate v2 needs 8 pods. The sandbox measures one pod at a time, but a pod carries less when more pods run: v2 falls
from 248/s with 1 pod to 175/s with 8. Our method doesn't know this and never corrects its costs from live data, so with less
spare room it settles one pod too low. `reactive_costs` has the same weakness. Tuning uses first launch only, so it can't
reveal it. **If tuning picks 0.75 or 0.85, we expect the method to fail the rule at the release.** The fixes would be to learn
the correction from live CPU readings, or to measure at several pod counts, each in a new, separately labelled round.

### Noise check failed, and one repeat allowed (written 27 December 2026, before any pilot run)
Four identical runs must agree within 10%. They didn't: p95 latency differed by 37.0% and CPU per request by 18.1%.

| Noise run | Started (IST) | p95 | CPU per request | Failed requests |
| --- | --- | --- | --- | --- |
| 1 | 06:28 | 3.44 ms | 1.536 ms | 0% |
| 2 | 06:40 | 3.44 ms | 1.536 ms | 0% |
| 3 | 13:05 | 3.60 ms | 1.587 ms | 0% |
| 4 | 13:17 | 4.74 ms | 1.818 ms | 0.065% |

The likely cause is that the laptop was in use: another program was opened during run 4, and the app's CPU use rose within the
same minute. That is not proven. Claude decided to repeat runs 3 and 4 **as a pair, once**, on an idle laptop, checked together
with runs 1 and 2 against the same 10% limit. The failed pair is kept and reported. If the check fails again, the pilot doesn't
start on this set-up. The load on the laptop from other programs is logged from here on, for reporting only.

### Four tuning runs repeated (written 27 December 2026, before repeating them)
Tuning also ran while the laptop was in use. Of the eight runs started between 11:12 and 12:39 IST, five used 16-31% more CPU per
request than the same setting on the other seed. Pairs outside that period agree within about 5%. The cause isn't known.

- **Repeated:** every competitor run from that period, whether or not it looked affected: `hpa_cpu` 60 and 80 on seed 102,
  `prophet` 15 on seed 101 and `prophet` 35 on seed 102. No `hpa_rate` run fell in it. The new values replace the old ones, the
  tuning rule is unchanged, and whatever it picks is used. The old runs are kept in `tuning-disturbed/` and reported.
- **Not repeated:** the period's other four runs, three of `ours` (both 0.65 runs and one at 0.75) and one of `reactive_costs`.
  We have already predicted that `ours` at 0.75 fails the release test and that 0.65 would avoid it. Tuning it again now
  could look like looking for a better answer, so `ours` stays at 0.75 and `reactive_costs` at 0.65. Any harm from the
  disturbance falls on our own method.

The repeats run on the idle laptop, just before the repeated noise check.

**Outcome (added 28 December 2026):** the repeats changed `prophet` from 25 to 15 s and nothing else. Two pauses at the owner's request
interrupted a repeat each time; those partial runs are in `discarded/` and were done again in full. A clean-up program ran for about
40 s during the `hpa_cpu` 80 repeat. The run was kept, because its CPU matched its partner's (1.11 and 1.13 times the ideal). The
noise check then passed: 3.9% in p95 and 2.9% in CPU per request.

### When a run is rejected because its autoscaler stopped (written 27 December 2026, before any pilot run)
Until now a run counted even if its autoscaler had crashed or could no longer read its metrics. The same demand now holds for all five:
it must still be working when the load ends.

- **HPA on CPU and on request rate:** Kubernetes must report the autoscaler as active (`ScalingActive`) at the end.
- **Prophet, ours and `reactive_costs`:** the log must show a decision at least every 60 s of the 10 measured minutes. They normally
  decide every 5 s.

How well an autoscaler scaled plays no part. A rejected run is kept with its reason and repeated; three in a row stop the pilot. The
number of rejected runs and their reasons are reported for each autoscaler, because crashing is a weakness too.

**Limits:** a Kubernetes autoscaler that lost its metrics for a while and recovered is not rejected, since that can happen normally
just after a release.

## Second round, after the pilot (agreed by the owner, 27 December 2026)
Planned before any pilot run and done whether the pilot passes or fails. It changes the method, so its results are reported
separately and never replace the pilot's.

1. **Measure costs with several copies running together.** Before release, measure with 1, 2, 4 and 8 copies under load, not
   just one. The method then knows how much each copy slows down as copies are added, and can ask for the right number from the
   first traffic reading. It still needs no history.
2. **Check against live CPU, as a safety net.** Compare the CPU the app really uses with what the measured costs predict, and
   correct the costs when they disagree.

- **Test them apart:** the pilot's method, with the first change alone, and with both, so each one's effect can be seen.
- **To state in the paper:** the slowdown belongs to the machine it was measured on. Costs measured on one kind of machine may
  not hold on another, or when other apps share it. The second change is there to catch that.
- **Before any run:** fix the rule and settings in writing, use seeds the pilot and tuning didn't use, and tune the competitors
  again with equal care. Check that measuring several copies together isn't already covered by earlier work before calling it
  new. Load-testing at several copy counts is common practice.

## Related work to read first
Found by a few searches, not a systematic review. Check every entry before citing it.
- *Autoscaling Stateful Microservices Under Variable Load and Traffic Uncertainty* (ResearchGate 404086525).
  A search summary says it covers releases with missing history. **Closest risk to the novelty claim.**
- ADAPT, arXiv 2605.15788: cold-start estimation with predictive control
- *Launch-Aware Predictive Autoscaling* (Liberte Journal 13(12), 2025): **read in full**. Prepares pods before launches on a calendar, but learns from past peaks and reports no
  measurements. It narrows the claim to services without history ([comparison](NOVELTY.md#the-closest-by-title-launch-aware-predictive-autoscaling)). Cite it.
- *Panorama*, arXiv 2612.13727 (ASE 2026): **read in full**. Needs hours of traffic to train and doesn't discuss a first launch, so the claim stands ([comparison](NOVELTY.md#checked-and-further-away-panorama)). Cite it.
- US patent 11,663,505 B2, *Estimating performance and required resources from shift-left analysis* (IBM, 2023): **read in full**. Predicts CPU per API call before release and weights services by call
  frequency, so neither is new on its own. No expected users, traffic forecast or live autoscaling ([comparison](NOVELTY.md#the-closest-on-measuring-before-release-an-ibm-patent)). Cite it.
- Slant, arXiv 2610.38778: costs per request class
- *Measure Once, Model Everywhere*, arXiv 2607.01246
- AWARE, USENIX ATC 2023
- ST-KEDA, Research Square rs-10249260: request forecasting with cost estimates
- Smart HPA, arXiv 2403.07909

## Next steps
Done: the pilot, which failed its rule ([results](RESULTS.md)). First launch passed; the costlier release failed as predicted.
Done: the [first launch with real traffic patterns](REAL_TRAFFIC.md) on the shop. Best service of the methods in the rule, but failed on CPU ([results](../pilot/results/real-traffic-shop/README.md)).
Done, on saved data and in simulation only: [the CPU fix, cost learning and memory](CPU_FIX.md), and [the choice of a second application](SECOND_APP.md).

The order agreed with the owner on 30 December 2026. Steps 3 to 5 wait for the owner's go-ahead:
1. Done in the cloud: Train Ticket prepared, with its Kubernetes set-up, load script and request costs.
2. **Done on 30-31 December 2026** ([plan and rule](TRIALS.md), [shop](../pilot/results/shop-tuning-trials/README.md), [Train Ticket](../pilot/results/train-ticket-check/README.md)): short trial runs on the shop and Train Ticket. They tune every autoscaler equally and are then thrown away. Ours runs with and without the
   forecast at the same fill target.
   **Then, on 31 December 2026:** the owner chose one more improvement before judged runs. The method now has a [launch plan](LAUNCH_PLAN.md), simulated only, and then [more CPU for running pods during a rush](METHOD_SEARCH.md),
   which passed its last simulated test. Then novelty became the main goal, and the method became [one forecast seeded before launch](NOVELTY.md) with that CPU as a borrowed helper. On the same day its weak spots were [questioned, fixed and tested again in simulation](SLOWDOWN.md), and a [systematic literature search](LITERATURE_SEARCH.md) was done.
   **Done on the evening of 31 December:** a measurement and twelve practice runs on the shop ([plan and pass mark](PRACTICE_RUNS.md), [outcome](../pilot/results/shop-practice-runs/README.md)). The method beat Kubernetes by request rate and missed its pass mark against Prophet. Twelve more [beside Prophet](PRACTICE_PROPHET.md) on two new patterns, chosen by the owner, **met the mark** ([outcome](../pilot/results/shop-prophet-runs/README.md)), so the method goes to [judged runs](JUDGED_SHOP.md) as it is once the owner gives a start time. The judged runs need new traffic patterns.
   **On 1 January 2027** the method changed again after the owner's questions about machine stress, slow sign-ins and the forecast ([what held up](STRESS_AND_CLUMPS.md), simulated only). [New practice runs](PRACTICE_AGAIN.md) therefore came before the judged ones, and **met their mark** the same day ([outcome](../pilot/results/shop-again-runs/README.md)). 
   **Done on 1 and 2 January 2027:** the [judged runs](JUDGED_SHOP.md), **passed** ([results](../pilot/results/judged-shop/README.md)). Ours had 5 s of poor service against 60 s for Prophet, with 18% less CPU. What our part adds beyond the borrowed top-up was not shown, because Kubernetes with the same top-up was level. On 2 January the owner asked for fixes and new ideas that don't need the boost. Most failed, and [one passed its simulated test](NEW_IDEAS.md): pods planned from the forecast and its own misses, without more CPU for running pods, also when nobody knows the number of users. Next: [two more tests](OWN_PART.md) of that method, on the shop and on Train Ticket. They wait for the owner.
3. Fix the rule, settings and new traffic patterns in writing. The [second round](SECOND_ROUND.md) was designed before the CPU fix. The owner wants one
   method for launches and releases, so decide here whether it tests the fixed method. Its success rule stays as confirmed. Every judged run is done at least three times, because identical trial runs differed by up to 110 s.
4. The long runs, including the costlier release that failed in the pilot.
5. Settle the main study's method changes, workloads and deciding measures, then run it.
