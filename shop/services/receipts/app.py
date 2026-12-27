"""Draws an order's receipt as a PDF."""
from fastapi import FastAPI, Response
from fpdf import FPDF

from stock import PRODUCTS

app = FastAPI(title="receipts")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/receipts/order")
def receipt(payment: str = "example", lines: str = "P0001:1", shipping: float = 3.0):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 14, "Fieldhouse receipt", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 8, f"Payment {payment}", new_x="LMARGIN", new_y="NEXT")
    total = shipping
    with pdf.table(col_widths=(60, 15, 25)) as table:
        table.row(("Item", "Quantity", "Price (USD)"))
        for line in lines.split(","):
            code, quantity = line.split(":")
            price = PRODUCTS[code]["price"] * int(quantity)
            total += price
            table.row((PRODUCTS[code]["name"], quantity, f"{price:.2f}"))
        table.row(("Delivery", "", f"{shipping:.2f}"))
        table.row(("Total", "", f"{total:.2f}"))
    return Response(bytes(pdf.output()), media_type="application/pdf")
