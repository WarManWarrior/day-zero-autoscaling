#!/usr/bin/env bash
# usage: PEAK=<req/s> ./run_one.sh launch|release <autoscaler> <seed>
# fixed pods:  PEAK=.. REPLICAS=8 RUNS=noise ./run_one.sh launch fixed 1
# load test:   PEAK=.. REPLICAS=4 VERSION=v2 RUNS=capacity/v2-4-900rps ./run_one.sh flat fixed 1
# RUNS picks the results folder (default runs, which judge.py reads); use tuning, noise or capacity otherwise.
# real traffic: PEAK=1339 RUNS=trace-trial ./run_one.sh trace <autoscaler> <1-5>        uses traces/launch-<seed>.json
# Starts from an empty namespace, runs one test and leaves the raw files in runs/.
set -euo pipefail
cd "$(dirname "$0")"
sit=$1 arm=$2 seed=$3 out=${RUNS:-runs}/$1/$2/$3 dir=autoscalers/$2
exec 9>/tmp/pilot-run.lock; flock -w 1800 9 || { echo "another run is still going" >&2; exit 1; }   # held until this run ends
[ -e "$out" ] && { echo "$out exists; never overwrite a run" >&2; exit 1; }
mkdir -p "$out"; chmod 777 "$out"
[ "$sit" != trace ] || cp "traces/launch-$seed.json" "$out/trace.json"
export OUT="$PWD/$out" SITUATION="$sit"
docker rm -f pilot-scaler pilot-k6 >/dev/null 2>&1 || true   # left over if an earlier run was killed
kubectl delete namespace pilot --ignore-not-found --wait
kubectl apply -f k8s/app.yaml -f k8s/haproxy.yaml -f k8s/prometheus.yaml
for d in app haproxy prometheus; do kubectl -n pilot rollout status deploy/$d --timeout=180s; done
{ date -Is; git rev-parse HEAD 2>/dev/null || true; uname -r; kubectl version; docker image inspect -f '{{.RepoTags}} {{.Id}}' pilot-app:v1 pilot-app:v2; cat /proc/loadavg; } > "$out/env.txt"
cp -r "$dir" "$out/autoscaler"; echo "PEAK=$PEAK REPLICAS=${REPLICAS:-} VERSION=${VERSION:-v1}" >> "$out/env.txt"
rec=
cleanup() { [ -z "$rec" ] || kill "$rec" 2>/dev/null || true; if [ -f "$dir/stop.sh" ]; then sh "$dir/stop.sh" || true; fi; }
trap cleanup EXIT
sh "$dir/start.sh"
kubectl -n pilot rollout status deploy/app --timeout=180s
sleep "${IDLE:-60}"                       # idle minute: metrics settle, still no traffic history
cpu() { kubectl get --raw /api/v1/nodes/k3d-pilot-server-0/proxy/metrics/cadvisor | grep '^container_cpu_usage_seconds_total.*container="app".*namespace="pilot"' || true; }
[ "$arm" != fixed ] || cpu > "$out/cpu-before.txt"
python3 recorder.py "$out/pods.csv" 9>&- & rec=$!
docker run --rm --name pilot-k6 --network k3d-pilot --cpuset-cpus "${LOAD_CPUS:-10-13}" -v "$PWD/load.js:/load.js:ro" -v "$PWD/$out:/out" \
  grafana/k6:2.4.0 run --quiet --no-usage-report -e SITUATION="$sit" -e SEED="$seed" -e PEAK="$PEAK" \
  -e URL=http://k3d-pilot-server-0:30080 -e OUT=/out /load.js > "$out/k6.log" 2>&1 & k6=$!
until grep -q START "$out/k6.log" || ! kill -0 $k6 2>/dev/null; do sleep 0.2; done
sed -n 's/.*START \([0-9.]*\).*/\1/p' "$out/k6.log" | head -1 > "$out/start.txt"
if [ "$sit" = release ]; then
  sleep "$(python3 -c "import time;print(max(0,$(cat "$out/start.txt")-time.time()))")"
  if [ -f "$dir/release.sh" ]; then sh "$dir/release.sh"; fi
  kubectl -n pilot patch deploy app -p '{"spec":{"template":{"metadata":{"labels":{"version":"v2"}},"spec":{"containers":[{"name":"app","image":"pilot-app:v2"}]}}}}'
fi
wait $k6 || echo "INVALID: k6 reported a failure or dropped requests" | tee "$out/INVALID"
kubectl -n pilot get hpa -o json > "$out/hpa.json"        # campaign.py rejects the run if its autoscaler had stopped working
kubectl -n pilot get events -o json > "$out/events.json"
kubectl -n pilot get pods -o json > "$out/pods-final.json"
# Queue, latency and errors over time, to check that they rise in the seconds judged short of capacity.
from=$(python3 -c "print(int($(cat "$out/start.txt"))-300)"); prom=/api/v1/namespaces/pilot/services/prometheus:9090/proxy/api/v1/query_range
for m in haproxy_backend_sessions_total haproxy_backend_current_queue haproxy_backend_total_time_average_seconds haproxy_backend_http_responses_total; do
  kubectl get --raw "$prom?query=$m%7Bproxy%3D~%22r_.*%22%7D&start=$from&end=$(date +%s)&step=5" > "$out/$m.json" || true
done
if [ "$arm" = fixed ]; then sleep 15; cpu > "$out/cpu-after.txt"; fi   # cAdvisor refreshes about every 10 s
