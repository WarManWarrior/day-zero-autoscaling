"""Suggests products, from what shoppers with similar baskets bought. CPU-heavy: it compares 5,000 shoppers each time."""
import heapq
import random
from collections import Counter

from fastapi import FastAPI

from stock import PRODUCTS

app = FastAPI(title="recommendations")


def _histories(shoppers=5000):
    rng, codes = random.Random(7), list(PRODUCTS)
    return [frozenset(rng.choices(codes, k=rng.randint(5, 40))) for _ in range(shoppers)]


HISTORIES = _histories()


def suggest(basket):
    """Products bought most by the 50 shoppers whose history overlaps the basket most (Jaccard similarity)."""
    basket = frozenset(basket)
    alike = heapq.nlargest(50, HISTORIES, key=lambda bought: len(basket & bought) / len(basket | bought))
    votes = Counter(code for bought in alike for code in bought if code not in basket)
    return [code for code, _ in votes.most_common(4)]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/recommendations/for")
def recommend(products: str = "P0001"):
    return suggest(products.split(","))
