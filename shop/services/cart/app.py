"""Shopping carts, kept in Redis so that any number of cart pods can serve any shopper."""
import os

import redis.asyncio as redis
from fastapi import FastAPI

app = FastAPI(title="cart")
store = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
KEEP_SECONDS = 3600


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/cart/view")
async def view(shopper: str = "guest"):
    return {code: int(n) for code, n in (await store.hgetall(f"cart:{shopper}")).items()}


@app.post("/cart/add")
async def add(shopper: str = "guest", product: str = "P0001", quantity: int = 1):
    async with store.pipeline() as steps:
        await steps.hincrby(f"cart:{shopper}", product, quantity).expire(f"cart:{shopper}", KEEP_SECONDS).execute()
    return {"added": product}


@app.post("/cart/empty")
async def empty(shopper: str = "guest"):
    await store.delete(f"cart:{shopper}")
    return {"emptied": shopper}
