#!/bin/sh
# Swap in v2's costs before its release. The rename means the file is never half-written.
set -e
kit=$(cd "$(dirname "$0")/.." && pwd)
. "$1/settings.env"
cp "$kit/$COSTS/v2.json" "$OUT/costs/next.json"
mv "$OUT/costs/next.json" "$OUT/costs/active.json"
