#!/bin/sh
# Save the autoscaler's decisions with the run, then remove its container.
docker logs pilot-scaler > "$OUT/scaler.log" 2>&1
docker rm -f pilot-scaler >/dev/null
