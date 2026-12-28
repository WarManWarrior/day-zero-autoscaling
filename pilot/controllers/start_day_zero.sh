#!/bin/sh
# Start one of our second-round versions. usage: OUT=.. controllers/start_day_zero.sh <autoscaler folder>
# Its settings.env gives FILL, COSTS (a folder holding v1.json and v2.json) and FLAGS.
set -e
kit=$(cd "$(dirname "$0")/.." && pwd)
. "$1/settings.env"
mkdir -p "$OUT/costs" && cp "$kit/$COSTS/v1.json" "$OUT/costs/active.json"
# shellcheck disable=SC2086
exec "$kit/controllers/run.sh" python day_zero.py --costs /out/costs/active.json \
  --metrics-url http://k3d-pilot-server-0:30404/metrics --namespace pilot --deployment app \
  --selector app=app --fill "$FILL" $FLAGS
