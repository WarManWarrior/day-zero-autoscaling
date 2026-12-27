"""Converts prices. Rates are fixed examples, not live ones."""
from fastapi import FastAPI, HTTPException

app = FastAPI(title="currency")
PER_DOLLAR = {"USD": 1.0, "EUR": 0.9, "GBP": 0.8, "INR": 85.0, "JPY": 150.0}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/currency/convert")
async def convert(amounts: str = "10.00", to: str = "EUR"):
    if to not in PER_DOLLAR:
        raise HTTPException(404, f"no rate for {to}")
    return [round(float(a) * PER_DOLLAR[to], 2) for a in amounts.split(",") if a]
