"""The shop's 2,000 products. Built from a fixed seed, so every service and every run sees the same ones."""
import random

SHELVES = {
    "Kitchen": ["kettle", "saucepan", "mixing bowl", "bread knife", "teapot", "colander", "chopping board", "mug"],
    "Garden": ["trowel", "watering can", "plant pot", "bird feeder", "garden fork", "hose reel", "seed tray", "lantern"],
    "Desk": ["notebook", "desk lamp", "pen tray", "bookend", "pencil case", "letter rack", "wall clock", "footrest"],
    "Outdoors": ["rucksack", "camping stove", "flask", "picnic rug", "head torch", "sleeping mat", "tent", "dry bag"],
}
LOOKS = ["Enamel", "Copper", "Oak", "Linen", "Steel", "Walnut", "Canvas", "Ceramic", "Bamboo", "Glass", "Cork", "Slate"]
COLOURS = ["green", "navy", "cream", "red", "charcoal", "yellow", "sky blue", "rust"]
USES = ["everyday use", "small spaces", "long weekends", "a busy household", "cold mornings", "gifts", "travel"]


def _build():
    rng, stock = random.Random(20261227), {}
    for n in range(2000):
        shelf = rng.choice(list(SHELVES))
        look, colour, thing = rng.choice(LOOKS), rng.choice(COLOURS), rng.choice(SHELVES[shelf])
        code = f"P{n:04d}"
        stock[code] = {
            "id": code, "name": f"{look} {thing}, {colour}", "shelf": shelf,
            "price": round(rng.uniform(4, 180), 2), "grams": rng.randrange(100, 6000, 50),
            "about": f"{look} {thing} in {colour}, made for {rng.choice(USES)}.",
        }
    return stock


PRODUCTS = _build()
