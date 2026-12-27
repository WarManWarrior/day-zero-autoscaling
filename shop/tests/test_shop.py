"""Checks that need no cluster.  pip install pytest -r shop/services/requirements.txt && python -m pytest shop/tests"""
import importlib
import sys
from pathlib import Path

import pytest

SHOP = Path(__file__).parents[1]
sys.path[:0] = [str(SHOP), str(SHOP / "services")]
from manifests import SERVICES, backend  # noqa: E402
from stock import PRODUCTS  # noqa: E402


@pytest.mark.parametrize("service", SERVICES)
def test_haproxy_knows_every_route(service):
    app = importlib.import_module(f"{service}.app").app
    built_in = {"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
    assert {route.path for route in app.routes} - built_in == set(SERVICES[service][2])


def test_every_route_is_counted_under_its_own_name():
    names = [backend(s, path) for s, (_, _, routes) in SERVICES.items() for path in routes]
    assert len(names) == len(set(names))


def test_second_release_of_search_forgives_typing_mistakes():
    from catalog import app as v1
    strict = v1.search_words
    from catalog.app_v2 import forgiving_search_words
    try:
        v1.search_words = strict
        assert v1.search("coper ketle") == []
        v1.search_words = forgiving_search_words
        assert v1.search("coper ketle")[0]["name"].startswith("Copper kettle")
    finally:
        v1.search_words = strict


def test_both_releases_suggest_four_other_products():
    from recommendations import app as v1
    first = v1.suggest
    from recommendations.app_v2 import suggest as second
    for suggest in (first, second):
        found = suggest(["P0420"])
        assert len(set(found)) == 4 and "P0420" not in found and set(found) <= set(PRODUCTS)


def test_payment_refuses_a_mistyped_card():
    from payment.app import valid
    assert valid("4242424242424242") and not valid("4242424242424241") and not valid("0")
