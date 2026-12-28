#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd)
exec "$here/../../controllers/start_day_zero.sh" "$here"
