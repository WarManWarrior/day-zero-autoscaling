"""Cheaper release: what is bought together is counted once at start-up, then only looked up."""
from collections import Counter, defaultdict

from recommendations import app as v1

TOGETHER = defaultdict(Counter)
for bought in v1.HISTORIES:
    for code in bought:
        TOGETHER[code].update(bought - {code})
TOGETHER = {code: counts.most_common(12) for code, counts in TOGETHER.items()}


def suggest(basket):
    votes = Counter()
    for code in basket:
        votes.update(dict(TOGETHER.get(code, [])))
    return [code for code, _ in votes.most_common() if code not in basket][:4]


v1.suggest = suggest
app = v1.app
