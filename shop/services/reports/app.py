"""A quarter's sales as a spreadsheet file, as a seller downloads it. Memory-heavy: it holds about 150,000 order lines at once."""
import csv
import io
import sqlite3
from pathlib import Path

from fastapi import FastAPI, Response

from stock import PRODUCTS

app = FastAPI(title="reports")
ORDERS = Path(__file__).parents[1] / "files" / "orders.db"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/reports/sales")
def sales(quarter: int = 1):
    db = sqlite3.connect(f"file:{ORDERS}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        lines = [dict(r) for r in db.execute("SELECT * FROM lines WHERE month BETWEEN ? AND ?", (quarter * 3 - 2, quarter * 3))]
    finally:
        db.close()
    for line in lines:
        product = PRODUCTS[line["product"]]
        line["name"], line["shelf"] = product["name"], product["shelf"]
    lines.sort(key=lambda line: (line["month"], line["day"], line["shelf"], line["name"]))
    out = io.StringIO()
    table = csv.DictWriter(out, ["month", "day", "shelf", "name", "product", "shopper", "quantity", "paid"])
    table.writeheader()
    table.writerows(lines)
    return Response(out.getvalue(), media_type="text/csv")
