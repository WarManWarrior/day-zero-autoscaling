"""Places an order: cart, products and delivery price, then payment, receipt and an empty cart."""
from fastapi import FastAPI, HTTPException

from calls import call, report_failed_calls

app = FastAPI(title="checkout")
report_failed_calls(app)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/checkout/order")
async def order(shopper: str = "guest", card: str = "4242424242424242", zone: str = "home"):
    cart = (await call("GET", "/cart/view", shopper=shopper)).json()
    if not cart:
        raise HTTPException(409, "the cart is empty")
    products = (await call("GET", "/catalog/products", ids=",".join(cart))).json()
    grams = sum(p["grams"] * cart[p["id"]] for p in products)
    delivery = (await call("GET", "/shipping/quote", grams=grams, zone=zone)).json()
    total = round(sum(p["price"] * cart[p["id"]] for p in products) + delivery["price"], 2)
    paid = (await call("POST", "/payment/charge", amount=total, card=card)).json()
    lines = ",".join(f"{code}:{n}" for code, n in cart.items())
    receipt = await call("POST", "/receipts/order", payment=paid["payment"], lines=lines, shipping=delivery["price"])
    await call("POST", "/cart/empty", shopper=shopper)
    return {"payment": paid["payment"], "total": total, "days": delivery["days"], "receipt_bytes": len(receipt.content)}
