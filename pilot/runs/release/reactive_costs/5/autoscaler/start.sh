#!/bin/sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/settings.env"
mkdir -p "$OUT/costs" && cp "$here/../../costs/v1.json" "$OUT/costs/active.json"
"$here/../../controllers/run.sh" python day_zero.py --costs /out/costs/active.json \
  --metrics-url http://k3d-pilot-server-0:30404/metrics --namespace pilot --deployment app \
  --selector app=app --fill "$FILL" --no-forecast
