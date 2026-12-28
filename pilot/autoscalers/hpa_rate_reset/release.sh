#!/bin/sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/settings.env"
sed "s/threshold: \"[0-9]*\"/threshold: \"$V2_RATE\"/" "$here/../hpa_rate/scaler.yaml" > "$OUT/scaler-v2.yaml"
grep -q "threshold: \"$V2_RATE\"" "$OUT/scaler-v2.yaml"
kubectl apply -f "$OUT/scaler-v2.yaml"
