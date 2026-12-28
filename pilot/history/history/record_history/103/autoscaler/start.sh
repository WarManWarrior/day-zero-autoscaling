#!/bin/sh
# HPA on CPU does the scaling while this logs CPU use, to give Prophet an hour of v1 history.
set -e
here=$(cd "$(dirname "$0")" && pwd)
kubectl apply -f "$here/../hpa_cpu/scaler.yaml"
"$here/../../controllers/run.sh" python prophet_scaler.py --record /out/v1-cpu.csv
