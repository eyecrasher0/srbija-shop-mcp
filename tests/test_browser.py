"""The browser bridge, with a small client in place of the extension."""

import asyncio
import json
import threading
import urllib.error
import urllib.request

import pytest

from srbija_shop import providers
from srbija_shop.browser import Browser
from srbija_shop.http import ShopError
from srbija_shop.models import SearchQuery
from srbija_shop.providers.browser_shops import BrowserShop

SITE = "https://shop.example"


def shop(answer, *, timeout=5, wrong_token=False, seen=None):
    def extension(url):
        page, fragment = url.split("#srbija-shop=")
        port, token = fragment.split(".", 1)
        if wrong_token:
            token = "x" * 32
        base = f"http://127.0.0.1:{port}"
        try:
            job = json.load(urllib.request.urlopen(f"{base}/job?token={token}"))
            if seen is not None:
                seen.append((page, job))
            if answer is not None:
                urllib.request.urlopen(f"{base}/result?token={token}", data=json.dumps(answer).encode())
        except urllib.error.HTTPError as error:
            if seen is not None:
                seen.append(error.code)

    def opener(url):
        threading.Thread(target=extension, args=(url,), daemon=True).start()

    return BrowserShop("test", "Test", SITE, Browser(timeout=timeout, opener=opener))


def test_search_filters_and_drops_foreign_or_broken_items():
    seen = []
    items = [{"title": "Skup", "url": SITE + "/p/1", "price": 90000, "image": None},
             {"title": "TV", "url": SITE + "/p/2", "price": 20000, "image": "https://i/2.png"},
             {"title": "Tuđ", "url": "https://shop.example.evil.rs/p/3", "price": 1},
             {"title": "Bez cene", "url": SITE + "/p/4"}, "junk"]
    result = asyncio.run(shop({"items": items}, seen=seen).search(SearchQuery(query="tv", price_to=50000)))
    assert [(i.id, i.price) for i in result.items] == [("p/2", 20000)]
    assert seen == [(SITE + "/", {"mode": "search", "query": "tv", "pages": 3, "debug": False})]


def test_details():
    product = {"@type": "Product", "name": "TV", "offers": {"price": 5, "availability": "InStock"}}
    item = asyncio.run(shop({"product": product}).details("p/2"))
    assert (item.title, item.price, item.in_stock, item.url) == ("TV", 5, True, SITE + "/p/2")
    for bad in ("../x", "/evil.rs", "a?b", "a#b"):
        with pytest.raises(ShopError, match="id returned"):
            asyncio.run(shop({}).details(bad))


def test_lost_search_is_an_error_not_a_result():
    with pytest.raises(ShopError, match="search page"):
        asyncio.run(shop({"items": [], "lost": True}).search(SearchQuery(query="x")))


def test_wrong_token_and_timeouts():
    seen = []
    with pytest.raises(ShopError, match="extension did not answer"):
        asyncio.run(shop({"items": []}, timeout=0.5, wrong_token=True, seen=seen).search(SearchQuery(query="x")))
    assert seen == [403]
    with pytest.raises(ShopError, match="captcha"):
        asyncio.run(shop(None, timeout=0.5).search(SearchQuery(query="x")))


def test_search_everywhere_never_opens_tabs(monkeypatch):
    monkeypatch.setattr(providers, "SHOPS", {"test": shop({"items": []})})
    assert asyncio.run(providers.search_everywhere(SearchQuery(query="x"), 5)).results == []
