"""Offline tests on made-up pages in KupujemProdajem's format."""

import asyncio
import json

import httpx
import pytest

from srbija_shop.text import hide_phones
from fastapi.testclient import TestClient
from mcp import Client

from srbija_shop import api, providers
from srbija_shop.http import NotFound, PoliteClient, ShopError
from srbija_shop.mcp_server import mcp
from srbija_shop.models import SearchQuery
from srbija_shop.providers.kupujemprodajem import KupujemProdajem

AD = {
    "id": 11, "name": "Test telefon &amp; futrola", "priceNumber": 210, "currencyAcronym": "eur",
    "priceText": "210 €", "conditionId": "used", "location": "Niš", "categoryName": "Mobilni",
    "groupName": "Apple", "type": "sell", "postedRaw": "2026-12-01 10:00:00",
    "adUrl": "/a/b/c/oglas/11", "smallImage": "https://img.examplecomundefined",
    "description": "Kao nov<br />Zovi 064/123-45-67 ili +381 64 1234567<br>IMEI 356789012345678",
    "ownerName": "SECRETNAME", "ownerPhone": "SECRETPHONE", "isPriceFixed": True,
    "photos": [{"original": "https://img.example/1.webp"}],
    "adAttributes": [{"attributes": [{"displayName": "Boja", "values": ["Crna"]}]}],
    "user": {"username": "SECRETNAME", "reviewsPositive": "1.072", "reviewsNegative": "1"},
}
WANTED = {"id": 12, "name": "Otkup", "priceNumber": 0, "priceText": "Kupujem", "type": "buy",
          "adUrl": "/a/b/d/oglas/12", "currencyAcronym": "rsd"}


def page(state):
    return ('<script id="__NEXT_DATA__" type="application/json">'
            + json.dumps({"props": {"initialReduxState": state}}) + "</script>")


@pytest.fixture
def site(monkeypatch):
    requests = []

    def handle(request):
        requests.append(request)
        path = request.url.path
        if path == "/":
            return httpx.Response(200, text=page({"location": {"byId": {"2": {"id": 2, "name": "Niš"}}}}))
        if path == "/pretraga":
            return httpx.Response(200, text=page({"search": {
                "total": 2, "page": 1, "pages": 1, "adsIds": [11, 12], "byId": {"11": AD, "12": WANTED}}}))
        if path.endswith("/oglas/11"):
            return httpx.Response(200, text=page({"ad": {"byId": {"11": AD}}}))
        if path.endswith("/oglas/13"):
            return httpx.Response(403)
        if path.endswith("/oglas/14"):
            return httpx.Response(200, text="<html>new design</html>")
        return httpx.Response(404)

    shop = KupujemProdajem(PoliteClient(min_interval=0, transport=httpx.MockTransport(handle)))
    shop.requests = requests
    monkeypatch.setitem(providers.SHOPS, shop.id, shop)
    return shop


def test_search_sends_filters_and_parses(site):
    result = asyncio.run(site.search(SearchQuery(
        query="telefon", price_from=0, price_to=300, currency="eur", city="nis", sort="price_desc", page=2)))
    assert dict(site.requests[-1].url.params) == {
        "keywords": "telefon", "priceFrom": "0", "priceTo": "300", "currency": "eur",
        "locationId": "2", "order": "price desc", "page": "2"}
    phone, wanted = result.items
    assert (phone.title, phone.price, phone.currency, phone.image) == ("Test telefon & futrola", 210, "eur", None)
    assert wanted.wanted and wanted.price is None and wanted.currency is None


def test_details_hide_personal_data(site):
    item = asyncio.run(site.details("11"))
    assert "SECRET" not in item.model_dump_json()
    assert item.description == "Kao nov\nZovi [phone hidden] ili [phone hidden]\nIMEI 356789012345678"
    assert item.attributes == {"Boja": "Crna"}
    assert item.seller_reviews_positive == 1072
    assert item.image == "https://img.example/1.webp"


def test_errors(site):
    for item_id, kind, text in [("99", NotFound, "removed"), ("13", ShopError, "403"),
                                ("14", ShopError, "format"), ("../x", ShopError, "digits")]:
        with pytest.raises(kind, match=text):
            asyncio.run(site.details(item_id))
    with pytest.raises(ShopError, match="no city"):
        asyncio.run(site.search(SearchQuery(query="x", city="Atlantida")))


def test_cache(site):
    async def twice():
        await site.details("11")
        await site.details("11")
    asyncio.run(twice())
    assert len(site.requests) == 1


def test_rest_api(site):
    client = TestClient(api.app)
    assert client.get("/shops/kupujemprodajem/search", params={"query": "telefon"}).json()["total"] == 2
    assert client.get("/shops/kupujemprodajem/search").status_code == 422
    assert client.get("/shops/kupujemprodajem/items/99").status_code == 404
    assert client.get("/shops/nope/items/1").status_code == 502


def test_foreign_phones_are_hidden():
    assert hide_phones("Viber +41 76 000 00 00, 0041760000000") == "Viber [phone hidden], [phone hidden]"
    assert hide_phones("VIN 12345678901, 197 000 km, 2007-2026") == "VIN 12345678901, 197 000 km, 2007-2026"


def test_mcp_tools(site):
    async def run():
        async with Client(mcp) as client:
            tools = {t.name for t in (await client.list_tools()).tools}
            good = await client.call_tool("search_items", {"shop": "kupujemprodajem", "query": "telefon"})
            short = await client.call_tool("search_items", {"shop": "kupujemprodajem", "query": "telefon", "limit": 1})
            assert len(short.structured_content["items"]) == 1
            assert "Showing 1 of 2" in short.structured_content["notes"][-1]
            bad = await client.call_tool("get_item", {"shop": "kupujemprodajem", "item_id": "99"})
            return tools, good, bad
    tools, good, bad = asyncio.run(run())
    assert tools == {"list_shops", "search_items", "search_all_shops", "search_cars", "search_homes", "get_item"}
    assert not good.is_error and good.structured_content["total"] == 2
    assert bad.is_error and "removed" in bad.content[0].text
