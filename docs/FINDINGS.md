# What we know about CloudForge (commit 36a3c8f)

## How it scales
- CloudForge reads routes from source code, runs each in a limited sandbox container, and fits a cost per request
  (CPU-seconds and memory) for each route.
- Demand = sum(request rate x route cost). Replicas = ceil(forecast demand / (pod capacity x 0.75)).
- Forecast: Holt's linear method, alpha 0.4, beta 0.2. The horizon is pod start-up time, updated from observed starts.
- Key files: `src/cloudforge/autoscaler/holt.py`, `controller/loop.py` (Kubernetes),
  `calibration/calibrator.py`, `ast_intel/scorer.py`, `evaluation/`.

## Weaknesses to fix or avoid
- **It waits.** The first two readings are warm-up and never scale, which hurts exactly at day zero.
- **The control loop blocks** while waiting for a new pod to become ready (`controller/loop.py`).
- **The AWS version is not usable for this study.** It reads CPU% once a minute and ignores route costs.
  Use the Kubernetes controller.
- **Default limits:** 20 replicas in Kubernetes, 10 tasks on AWS.
- **Languages:** the deep analysis targets HTTP apps such as FastAPI and Express. As far as we know, Online
  Boutique's services mostly use gRPC, so it does not fit directly.

## Existing evidence
- **480 runs in `artifacts/gate_c/full_480` are simulated.** Demand was computed from the controller's own costs,
  so the controller had perfect information. 5 seeds, 80 simulated seconds, latency from a formula, no
  Smart HPA or ProSmart baseline, no launch scenario. Do not use as evidence of improvement.
- In a re-run, memory savings came from right-sized containers, not the scaling algorithm: default HPA 13.9 GB-s,
  calibrated HPA 6.3, full CloudForge 6.3. Service-level violations were 2.35%, 0.80% and 1.49%.
- **Code-only cost ranking did not pass its test:** CPU rank correlation 0.78, p = 0.08; memory 0.49. Treat code
  analysis as a guide to what to measure, not as the cost estimate.
- **One real scaling event exists** (`artifacts/gate_b`): one app, 1 to 2 replicas, on k3d. The new pod was ready in
  2 s. Proactive scaling gains little when start-up is that fast, so report results against start-up time.

## Day-zero simulation (`prior/day_zero_simulation.py`)
Sudden 20-core demand, 45 s start-up. **Simulation only.** It assumes request costs are known exactly in the
"measured" row and does not include a rate-based HPA.

| Autoscaler | Unmet demand over 10 min | Time to enough capacity |
|---|---|---|
| Kubernetes HPA, CPU 70% | 38.4% | 330 s |
| CloudForge on Kubernetes today | 9.6% | 60 s |
| Act on first reading, measured costs | 8.0% | 50 s |
| Act on first reading, code-only costs | 8.0%, at a median 2.1x the replicas needed | 50 s |

On a 120 s ramp, today's controller did better than acting on the first reading alone: 2.3% against 5.2% unmet.
The likely best design acts on the first reading and also forecasts.

The scripts in `prior/` run from the root of a CloudForge checkout with CloudForge installed.

## Scale claims
Nothing supports "millions of users". One million active users at one request per 10 s is 100,000 requests/s,
about 275 busy cores at 2.75 ms each, or 367 with 25% headroom. Claim only what is measured.
