#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd)
exec "$here/../../controllers/release_day_zero.sh" "$here"
