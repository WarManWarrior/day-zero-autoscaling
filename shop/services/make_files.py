"""Build step: write the shop's order records and the sample phone photos to files/."""
import random
import sqlite3
from pathlib import Path

from PIL import Image, ImageFilter

from stock import PRODUCTS

FILES = Path(__file__).parent / "files"


def orders(path, rows=600_000):
    """One year of order lines, about 50,000 a month."""
    rng, codes = random.Random(1), list(PRODUCTS)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE lines (month INT, day INT, shopper INT, product TEXT, quantity INT, paid REAL)")
    db.executemany("INSERT INTO lines VALUES (?,?,?,?,?,?)", (
        (rng.randint(1, 12), rng.randint(1, 28), rng.randrange(5000), code := rng.choice(codes), q := rng.randint(1, 4),
         round(PRODUCTS[code]["price"] * q, 2)) for _ in range(rows)))
    db.execute("CREATE INDEX by_month ON lines (month)")
    db.commit()
    db.close()


def photos(folder, count=4):
    """12-megapixel JPEGs, the size a phone takes, stored sideways with an orientation tag as phones do."""
    for n in range(count):
        random.seed(n)
        small = Image.frombytes("RGB", (252, 189), random.randbytes(252 * 189 * 3)).filter(ImageFilter.GaussianBlur(3))
        photo, exif = small.resize((4032, 3024), Image.Resampling.BICUBIC), Image.Exif()
        exif[0x0112] = 6
        photo.save(folder / f"photo{n}.jpg", quality=90, exif=exif)


if __name__ == "__main__":
    FILES.mkdir(exist_ok=True)
    orders(FILES / "orders.db")
    photos(FILES)
