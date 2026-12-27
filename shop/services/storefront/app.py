"""The website. Every page is built from calls to the other services."""
import asyncio
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, Form, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from calls import call, report_failed_calls
from stock import SHELVES

app = FastAPI(title="storefront")
report_failed_calls(app)
pages = Jinja2Templates(Path(__file__).parent / "pages")
SIGNS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "JPY": "¥"}


async def visitor(request: Request):
    return {"shopper": request.cookies.get("shopper") or uuid.uuid4().hex, "currency": request.cookies.get("currency", "USD")}


async def show(request, page, who, products=(), **more):
    """Fill in a page, with product prices in the shopper's currency."""
    prices = []
    if products:
        prices = (await call("GET", "/currency/convert", to=who["currency"],
                             amounts=",".join(str(p["price"]) for p in products))).json()
    shown = [{**p, "shown": f"{SIGNS[who['currency']]}{price:,.2f}"} for p, price in zip(products, prices)]
    response = pages.TemplateResponse(request, page, {
        "products": shown, "shelves": list(SHELVES), "currencies": list(SIGNS), "currency": who["currency"], **more})
    response.set_cookie("shopper", who["shopper"], httponly=True, samesite="lax")
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
async def home(request: Request, shelf: str = "Kitchen", who=Depends(visitor)):
    products = (await call("GET", "/catalog/shelf", name=shelf)).json()
    return await show(request, "list.html", who, products, title=shelf, shelf=shelf)


@app.get("/search")
async def search(request: Request, q: str = "copper kettle", who=Depends(visitor)):
    products = (await call("GET", "/catalog/search", q=q)).json()
    return await show(request, "list.html", who, products, title=f"Results for “{q}”", q=q)


@app.get("/product")
async def product(request: Request, id: str = "P0001", who=Depends(visitor)):
    wanted, alike = await asyncio.gather(
        call("GET", "/catalog/products", ids=id), call("GET", "/recommendations/for", products=id))
    others = (await call("GET", "/catalog/products", ids=",".join(alike.json()))).json()
    return await show(request, "product.html", who, wanted.json() + others)


@app.get("/cart")
async def cart(request: Request, who=Depends(visitor)):
    lines = (await call("GET", "/cart/view", shopper=who["shopper"])).json()
    products = (await call("GET", "/catalog/products", ids=",".join(lines))).json() if lines else []
    return await show(request, "cart.html", who, products, lines=lines)


@app.post("/cart/add")
async def add(product: str = Form("P0001"), quantity: int = Form(1, ge=1, le=10), who=Depends(visitor)):
    await call("POST", "/cart/add", shopper=who["shopper"], product=product, quantity=quantity)
    response = RedirectResponse("/cart", status_code=303)
    response.set_cookie("shopper", who["shopper"], httponly=True, samesite="lax")
    return response


@app.post("/checkout")
async def checkout(request: Request, card: str = Form("4242424242424242"), zone: str = Form("home"), who=Depends(visitor)):
    order = (await call("POST", "/checkout/order", shopper=who["shopper"], card=card, zone=zone)).json()
    return await show(request, "message.html", who, title="Order placed",
                      text=f"Payment {order['payment'][:8]} for ${order['total']:,.2f}. Delivery takes {order['days']} days.")


@app.post("/currency")
async def currency(to: str = Form("EUR")):
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("currency", to if to in SIGNS else "USD", samesite="lax")
    return response


@app.get("/account")
async def account(request: Request, who=Depends(visitor)):
    return await show(request, "account.html", who)


@app.post("/login")
async def login(request: Request, password: str = Form("demo-password"), who=Depends(visitor)):
    await call("POST", "/accounts/login", shopper=who["shopper"], password=password)
    return await show(request, "message.html", who, title="Signed in", text="Your cart and orders are on this account.")


@app.post("/photo")
async def photo(request: Request, photo: int = Form(0), who=Depends(visitor)):
    sizes = (await call("POST", "/photos/review", photo=photo)).json()["bytes"]
    return await show(request, "message.html", who, title="Photo added",
                      text=f"Saved in {len(sizes)} sizes. Thank you for the review.")


@app.get("/report")
async def report(quarter: int = 1):
    """No sign-in check: this is a lab app, so keep it off the public internet."""
    made = await call("GET", "/reports/sales", quarter=quarter)
    return Response(made.content, media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=sales-q{quarter}.csv"})
