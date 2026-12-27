"""Delivery prices by weight and zone."""
from fastapi import FastAPI

app = FastAPI(title="shipping")
ZONES = {"home": (3.0, 0.8), "abroad": (9.0, 2.5)}  # dollars: fixed part, and per kilogram


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/shipping/quote")
async def quote(grams: int = 500, zone: str = "home"):
    fixed, per_kilo = ZONES.get(zone, ZONES["abroad"])
    return {"price": round(fixed + per_kilo * grams / 1000, 2), "days": 2 if zone == "home" else 7}
