#!/bin/sh
exec kubectl apply -f "$(dirname "$0")/../hpa_rate/scaler.yaml"
