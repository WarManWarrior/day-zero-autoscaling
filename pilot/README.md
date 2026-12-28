# Pilot kit
Runs one small app under five autoscalers, at first launch and after a costlier release. The success rule is in
`docs/PLAN.md`. Run everything from this folder, in a Linux or WSL terminal.

| Autoscaler | Reads | Setting to tune |
| --- | --- | --- |
| `hpa_cpu` | pod CPU | `scaler.yaml`: target 60, 70, 80% |
| `hpa_rate` | HAProxy request rate, through KEDA | `scaler.yaml`: 65, 75, 85% of one v1 pod's measured capacity |
| `prophet` | pod CPU, forecast with Prophet | `settings.env`: `HORIZON` 15, 25, 35 s |
| `ours` | HAProxy request rate x costs measured before release, with a short forecast | `settings.env`: `FILL` 0.65, 0.75, 0.85 |
| `reactive_costs` | the same program with `--no-forecast`; reported, not counted in the rule | `settings.env`: `FILL` 0.65, 0.75, 0.85 |

`fixed` holds a set number of pods for load and noise tests. `record_history` collects Prophet's hour of v1 history.

## Files
- `app/`: v1 and the costlier v2, adapted from CloudForge `benchmarks/gate_c/fastapi_calibration.py` at `36a3c8f`
- `k3d.yaml`, `k8s/`: cluster, app, HAProxy and Prometheus
- `controllers/`: our autoscaler, the Prophet one, and `measure_costs.py`, which calls CloudForge's sandbox unchanged
- `autoscalers/`: one folder each. `start.sh` runs before the load, `release.sh` at the release, `stop.sh` at the end
- `load.js`, `recorder.py`, `run_one.sh`: one test run
- `campaign.py`: every remaining stage in order, unattended
- `round2.py`: the same for the second round
- `real_launch.py`, `traces.py`: first launch with real traffic patterns
- `judge.py`: applies the success rule
- `summarise.py`: numbers every run in order and writes a readable page for each
- `plot.py`: draws the graphs from the saved files (needs matplotlib)

## Set up
```bash
docker build --build-arg VERSION=v1 -t pilot-app:v1 app
docker build --build-arg VERSION=v2 -t pilot-app:v2 app
docker build -t pilot-controllers controllers
k3d cluster create --config k3d.yaml
docker update --cpuset-cpus 0-9 k3d-pilot-server-0
k3d image import pilot-app:v1 pilot-app:v2 -c pilot
docker pull grafana/k6:2.4.0
```
Install KEDA 2.20 too. Keep it and Prometheus running for every autoscaler, so all carry the same overhead.

## Order of work
`campaign.py` does steps 2 to 6 unattended, commits the settings before the first pilot run, and stops if a check fails.
Restart it with the same command and it carries on where it stopped:
```bash
nohup python3 campaign.py >> campaign.log 2>&1 &
```
By hand, the steps are:

1. Check start-up takes 14 to 16 s, then complete one run of each autoscaler on seed 101 and discard it.
2. Load-test with fixed pods, for example
   `PEAK=1200 REPLICAS=4 VERSION=v1 RUNS=capacity/v1-4-1200 ./run_one.sh flat fixed 1`. Set the peak rate and v2's `RULES`.
3. `python controllers/measure_costs.py v1`, then `v2`. Don't correct the costs with the load tests.
4. Record Prophet's history, using the measured peak:
   `PEAK=1300 RUNS=history ./run_one.sh history record_history 103`, then
   `cp history/history/record_history/103/v1-cpu.csv history/`.
5. Tune on seeds 101 and 102 at first launch only, with `RUNS=tuning/<setting>`. Commit the chosen settings.
6. Noise runs, then the pilot: `PEAK=1300 ./run_one.sh launch ours 1`, and so on for each seed and autoscaler.
7. `python3 judge.py runs`
8. `python3 plot.py all`, then `python3 summarise.py`: writes the graphs, the numbered run list and a page per run to `results/`.
   Open `results/index.html`.
   Pilot results stay hidden there until all 50 runs are finished

## First launch with real traffic on the small app
This is the backup for the [shop's version](../shop/study/README.md). `docs/REAL_TRAFFIC.md` has the design. Rebuild `pilot-controllers`, keep the pilot's app images, and run this before the second round:
```bash
mkdir -p real-launch && nohup python3 real_launch.py >> real-launch/log.txt 2>&1 &
python3 real_launch.py judge        # when all 25 runs are done
python3 plot.py all --real && python3 summarise.py --real      # writes real-launch/results/
```
`traces/` already holds the five patterns; `traces.py` made them.

## Second round
`docs/SECOND_ROUND.md` has the design. Rebuild `pilot-controllers` first, and use the app images the pilot used. Then:
```bash
mkdir -p round2 && nohup python3 round2.py >> round2/log.txt 2>&1 &
python3 round2.py judge             # when all 75 runs are done
python3 plot.py all --second && python3 summarise.py --second
```
It never changes the pilot's data. It does change the tuned values of `hpa_cpu`, `hpa_rate` and `prophet` in `autoscalers/`; the pilot's
are in commit `b3131a6` and in each run's own folder. The versions of our method are the `ours2` folders, and `hpa_rate_reset` is
the request-rate HPA whose target is reset for v2.

## Settings chosen from a simulation
Our autoscaler forecasts growth only when demand rose by more than 15% of its current level since the last reading, 5 s
earlier. That threshold came from a planning simulation whose load wobbles by 5%, the same wobble `load.js` uses. It is a
simulation-chosen setting, not a result, and the paper must say so. It stays at 15% for every run.

On a steady ramp from zero, a 5-second rise falls below 15% after about 33 s, however long the ramp is. From then on our
method behaves exactly like `reactive_costs`. Before any tuning, the same simulation compared longer windows (150 seeds,
first launch, CPU relative to HPA on request rate). They kept the forecast on for longer, but cost more CPU and did not
reduce the shortage, so the rule was kept:

| Growth measured over | Seconds short | Extra CPU |
| --- | --- | --- |
| 5 s (used) | 7 | 12% |
| 10 s | 8 | 30% |
| 15 s | 10 | 30% |
| 20 s | 11 | 31% |
| no forecast | 39 | 3% |

## Preparation measurements (27 December 2026)
These set up the pilot. None of them compares autoscalers.

| Pods | v1 carries | v2 carries | v1 / v2 |
| --- | --- | --- | --- |
| 1 | 388/s | 248/s | 1.56 |
| 2 | 804/s | 496/s | 1.62 |
| 4 | 1,448/s | 925/s | 1.57 |
| 8 | 2,268/s | 1,400/s | 1.62 |
| 12 | not tested | 1,889/s | |

- **Peak load:** 1,339 requests/s.
- **v2 costs about 1.6 times v1, not 2.0.** Its 25 rules were set by comparing v2 at 8 pods with v1 at 4 (0.97 of the target).
  But one v1 pod also carries 22% less at 8 pods than at 4, so at equal pod counts the ratio is lower. The release still
  needs about twice the pods at peak.
- **Measured costs, CPU ms per request (v1, v2):** health 0.475, 0.475; pbkdf2 2.377, 2.374; matrix 0.668, 2.680; buffer
  0.676, 0.655. Repeats varied by 10-17% for v1 and 1-3% for v2.
- **The interference check failed.** A second load generator on the load processors changed the app's p95 latency and CPU per
  request by more than the 5% limit, twice: +12.9% and +9.9%, then +10.8% and +8.9% with more memory free. The cause is not
  known.
- **Identical runs agreed at first, then not.** Two noise runs early on 27 December differed by 0.1% or less. Two more at midday,
  with the laptop in use, brought the spread to 37.0% in p95 latency and 18.1% in CPU per request, against a 10% limit. The
  campaign stopped. The pair was repeated once on an idle laptop and passed: 3.9% and 2.9% over the four runs, then 6.7% and 5.4%
  with two more after the pilot. `docs/PLAN.md` has the details.
- Everything ran in Docker inside WSL's Ubuntu, not in Docker Desktop.

### Practice runs: tuning (27 December 2026)
**These pick settings. They are not results** and don't show which autoscaler is better: first launch only, two runs per setting,
some made while the laptop was in use. Time short is the average number of seconds, out of 600, without enough pods. CPU is
relative to the ideal; settings above 1.35 are ruled out.

| Autoscaler | Setting | Time short | CPU |
| --- | --- | --- | --- |
| `hpa_cpu` | 60% (r) | 71.5 s | 1.60 |
| | 70% | 134 s | 1.31 |
| | **80%** (r) | 127 s | 1.12 |
| `hpa_rate` | 252/s | 38 s | 1.44 |
| | **291/s** | 42.5 s | 1.23 |
| | 330/s | 54 s | 0.99 |
| `prophet` | **15 s ahead** (r) | 126.5 s | 1.51 |
| | 25 s ahead | 116 s | 1.58 |
| | 35 s ahead (r) | 107 s | 1.67 |
| `ours` | 0.65 (n) | 7 s | 1.31 |
| | **0.75** (n) | 6.5 s | 1.24 |
| | 0.85 | 14 s | 1.03 |
| `reactive_costs` | **0.65** | 30.5 s | 1.24 |
| | 0.75 (n) | 42 s | 1.20 |
| | 0.85 | 53 s | 0.99 |

Bold: chosen by the tuning rule. (r): one of its two runs fell in the disturbed period and was repeated before the pilot; the
table has the new values. The repeats changed one choice, `prophet` from 25 to 15 s. (n): at least one run fell in that period but isn't repeated; `docs/PLAN.md` says
why. Prophet went over the CPU limit at every setting, so the rule took the one using the least CPU.

## What was checked before the pilot
The pilot's results are in [`docs/RESULTS.md`](../docs/RESULTS.md). These are set-up checks on a throwaway k3s v1.35.5 cluster in a cloud container, with shortened
load, a 2 s start delay and made-up costs. Their numbers say nothing about which autoscaler is better.

- `run_one.sh` completed for `ours` and `prophet` at a release, `prophet` and `reactive_costs` at first launch, `hpa_cpu`
  at a release, and `record_history`. No requests were dropped.
- `hpa_rate`: only its Prometheus query was checked, and it read the planned rate. KEDA couldn't be installed there.
- `measure_costs.py`: it finds all four routes and starts CloudForge's sandbox, which stopped because it needs cgroup v2.
  It hasn't completed a measurement.
- `python -m pytest tests` covers the autoscalers' decisions and the success rule. It needs `pytest`, `prophet` and
  `kubernetes`.

On the lab machine, with the real k3d cluster and KEDA 2.20.2, pods took 14 s to become ready, and a full 10-minute `hpa_rate`
run at 60 requests/s completed: 34,000 requests, none failed or dropped, and KEDA read 57 to 61 requests/s. This too is a
set-up check, with a placeholder target.
