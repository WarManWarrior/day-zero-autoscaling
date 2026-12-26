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
- `judge.py`: applies the success rule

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
nohup python3 campaign.py > campaign.log 2>&1 &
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

## What has been checked
No experiment has been run. These are set-up checks on a throwaway k3s v1.35.5 cluster in a cloud container, with shortened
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
