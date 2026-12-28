#!/bin/sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/settings.env"
# At first launch there is no history. Before a release it has an hour of v1.
if [ "$SITUATION" = release ]; then
  cp "$here/../../${HISTORY:-history/v1-cpu.csv}" "$OUT/history.csv"
  set -- --history /out/history.csv
fi
"$here/../../controllers/run.sh" python prophet_scaler.py --horizon "$HORIZON" --target "${TARGET:-0.70}" "$@"
