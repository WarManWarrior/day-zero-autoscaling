"""Pilot app: CloudForge benchmarks/gate_c/fastapi_calibration.py at 36a3c8f, plus one version switch."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from fastapi import FastAPI

app = FastAPI(title="CloudForge Benchmark FastAPI", version="1.0.0")
RULES = 36  # set during preparation so the mix costs 2.0x v1, then frozen
APP_ENV = os.getenv("APP_ENV", "benchmark")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": APP_ENV}


@app.get("/pbkdf2")
def pbkdf2_cpu() -> dict[str, str]:
    derived = hashlib.pbkdf2_hmac("sha256", b"bench-secret", b"bench-salt", 15000)
    return {"derived": derived.hex()}


@app.get("/matrix")
def matrix_serializer() -> dict[str, Any]:
    # Costlier release: each cell is now checked against RULES rules.
    mat = [[sum((i * k + j) % 997 for k in range(RULES)) for j in range(40)] for i in range(40)]
    encoded = json.dumps(mat)
    return {"rows": len(mat), "bytes": len(encoded)}


@app.get("/buffer")
def buffer_aggregator() -> dict[str, int]:
    buf = bytearray(4 * 1024 * 1024)
    total = 0
    for idx in range(0, len(buf), 4096):
        buf[idx] = (idx // 4096) % 251
        total += buf[idx]
    return {"bytes": len(buf), "checksum": total}
