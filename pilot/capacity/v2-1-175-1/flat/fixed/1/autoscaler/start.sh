#!/bin/sh
# No autoscaler: hold REPLICAS pods of VERSION. Used for load tests and noise runs.
set -e
kubectl -n pilot patch deploy app -p "{\"spec\":{\"replicas\":${REPLICAS:?set REPLICAS},\"template\":{\"metadata\":{\"labels\":{\"version\":\"${VERSION:-v1}\"}},\"spec\":{\"containers\":[{\"name\":\"app\",\"image\":\"pilot-app:${VERSION:-v1}\"}]}}}}"
