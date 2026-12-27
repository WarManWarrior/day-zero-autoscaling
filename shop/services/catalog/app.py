"""Products and search."""
from fastapi import FastAPI, HTTPException

from stock import PRODUCTS

app = FastAPI(title="catalog")
WORDS = {code: set(f"{p['name']} {p['about']} {p['shelf']}".lower().replace(",", "").replace(".", "").split())
         for code, p in PRODUCTS.items()}


def score(wanted, words):
    """How many of the shopper's words a product has."""
    return sum(word in words for word in wanted)


def search_words(query):
    return query.lower().split()[:8]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/catalog/shelf")
async def shelf(name: str = "Kitchen", page: int = 0):
    found = [p for p in PRODUCTS.values() if p["shelf"] == name]
    return found[page * 12:page * 12 + 12]


@app.get("/catalog/products")
async def products(ids: str = "P0001"):
    try:
        return [PRODUCTS[code] for code in ids.split(",")]
    except KeyError as missing:
        raise HTTPException(404, f"no product {missing}") from None


@app.get("/catalog/search")
def search(q: str = "copper kettle"):
    wanted = search_words(q)
    scored = ((score(wanted, words), code) for code, words in WORDS.items())
    best = sorted((s for s in scored if s[0]), key=lambda s: (-s[0], s[1]))[:12]
    return [PRODUCTS[code] for _, code in best]
