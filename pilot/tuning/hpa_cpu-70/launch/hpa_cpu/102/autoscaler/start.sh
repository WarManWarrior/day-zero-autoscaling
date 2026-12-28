#!/bin/sh
kubectl apply -f "$(dirname "$0")/scaler.yaml"
