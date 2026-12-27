"""Prepares a customer's review photo. Heavy on memory and CPU: a 12-megapixel photo is about 36 MB once opened.

The photo itself is already on disk, as when a phone uploads straight to file storage and the shop then processes it.
"""
import io
from pathlib import Path

from fastapi import FastAPI
from PIL import Image, ImageOps

app = FastAPI(title="photos")
FILES = Path(__file__).parents[1] / "files"
WIDTHS = (1600, 800, 200)  # full view, product page, thumbnail


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/photos/review")
def review(photo: int = 0):
    with Image.open(FILES / f"photo{photo % 4}.jpg") as original:
        upright = ImageOps.exif_transpose(original)  # turns it, and drops the orientation tag
    sizes = {}
    for width in WIDTHS:
        copy = upright.resize((width, upright.height * width // upright.width), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        copy.save(out, "JPEG", quality=85)
        sizes[width] = out.tell()
    return {"bytes": sizes}
