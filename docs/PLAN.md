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

## Measurements
The base paper's CPU metrics and durations, plus p95/p99 latency, failed requests, time to enough capacity, and CPU
allocated. Establish true demand separately, by load-testing each version at fixed replica counts.
Report confidence intervals and paired tests with correction for multiple comparisons.

## Stages
1. **Pilot**, local Kubernetes (k3d). One app, first launch and costlier release, 5 runs each,
   autoscalers 1, 2, 4 and 6.
2. **Main study**, same lab, at least 10 runs per case, one multi-service HTTP app plus others.
3. **Confirmation**, one short cloud run. It costs money, so agree a budget first.

Keep the load generator off the cluster's CPU cores, and record noise with repeated identical runs.

## Proposed pilot success rule (confirm before the first run)
At least 30% less time short of capacity than the best competitor, with no more than 10% extra CPU allocated.
If it misses, change the idea before the main study.

## Related work to read first
Found by a few searches, not a systematic review. Check every entry before citing it.
- *Autoscaling Stateful Microservices Under Variable Load and Traffic Uncertainty* (ResearchGate 404086525).
  A search summary says it covers releases with missing history. **Closest risk to the novelty claim.**
- ADAPT, arXiv 2605.15788: cold-start estimation with predictive control
- Slant, arXiv 2610.38778: costs per request class
- *Measure Once, Model Everywhere*, arXiv 2607.01246
- AWARE, USENIX ATC 2023
- ST-KEDA, Research Square rs-10249260: request forecasting with cost estimates
- Smart HPA, arXiv 2403.07909

## Next steps
1. Read the closest paper above and confirm the gap is still open.
2. Try to run the base paper's published code.
3. Check the lab machine: CPU cores, memory, Docker, k3d.
4. Choose the pilot app and make a second, costlier version.
5. Confirm the success rule, then run the pilot.
