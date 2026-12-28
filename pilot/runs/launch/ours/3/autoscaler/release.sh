#!/bin/sh
# Swap in the costs measured for v2 before its release. The rename means the file is never half-written.
set -e
cp "$(dirname "$0")/../../costs/v2.json" "$OUT/costs/next.json"
mv "$OUT/costs/next.json" "$OUT/costs/active.json"
