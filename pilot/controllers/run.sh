#!/bin/sh
# usage: OUT=<results folder> controllers/run.sh <command...>
# Starts one autoscaler container on processors 10-13, away from the cluster.
set -e
kit=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$kit/.kube" && chmod 700 "$kit/.kube"
k3d kubeconfig get pilot | sed 's#server: .*#server: https://k3d-pilot-server-0:6443#' > "$kit/.kube/config"
docker rm -f pilot-scaler >/dev/null 2>&1 || true
docker run -d --name pilot-scaler --network k3d-pilot --cpuset-cpus "${LOAD_CPUS:-10-13}" \
  -v "$kit/.kube:/kube:ro" -v "${OUT:?set OUT}:/out" pilot-controllers "$@" >/dev/null
sleep 5
docker inspect -f '{{.State.Running}}' pilot-scaler | grep -q true || { docker logs pilot-scaler >&2; exit 1; }
