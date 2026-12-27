"""Costlier release: search now forgives typing mistakes ("coper ketle"), by comparing with every word in the shop."""
from catalog import app as v1

VOCABULARY = sorted(set().union(*v1.WORDS.values()))


def distance(a, b):
    """Levenshtein distance: how many letters must change to turn one word into the other."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def forgiving_search_words(query):
    return [min(VOCABULARY, key=lambda known: distance(word, known)) for word in query.lower().split()[:8]]


v1.search_words = forgiving_search_words
app = v1.app
