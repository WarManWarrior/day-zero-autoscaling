"""Pretends to take a card payment. It checks the number's format and charges nothing."""
import uuid

from fastapi import FastAPI, HTTPException

app = FastAPI(title="payment")


def valid(card):
    """Luhn check, which catches mistyped card numbers."""
    digits = [int(d) for d in reversed(card)]
    total = sum(digits[::2]) + sum(sum(divmod(2 * d, 10)) for d in digits[1::2])
    return total > 0 and total % 10 == 0


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/payment/charge")
async def charge(amount: float = 10.0, card: str = "4242424242424242"):
    if not card.isdigit() or not valid(card):
        raise HTTPException(402, "card refused")
    return {"payment": uuid.uuid4().hex, "amount": amount}
