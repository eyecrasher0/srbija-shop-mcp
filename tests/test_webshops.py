"""Offline tests on made-up pages that follow each shop's markup."""

import asyncio
import json

import httpx
import pytest

from srbija_shop import providers
from srbija_shop.http import PoliteClient, ShopError
from srbija_shop.models import SearchQuery
from srbija_shop.providers.webshops import Ananas, PcPractic, Tehnomedia, Uspon

CARDS = {
    Ananas: lambda n, p: f'''<li class="ais-Hits-item"><a href="/proizvod/tv-{n}/{n}"><img src="/app2/x">
        <p data-testid="product-card-merchant-name">Firma</p><h2 data-testid="product-card-title">TV {n}</h2>
        <span><span>{p}<span>RSD</span></span></span></a></li>''',
    Tehnomedia: lambda n, p: f'''<article class="tm-product-single"><div class="product-image"><img src="https://i/{n}.png">
        </div><div class="product-category">TV</div><a class="product-link" href="https://www.tehnomedia.rs/proizvod/tv-{n}">
        TV {n}</a><span class="tm-product-price">{p},00</span></article>''',
    PcPractic: lambda n, p: f'''<li><article><img src="https://i/{n}.webp"><h3><a href="/p/tv-{n}">T<wbr>V {n}</a></h3>
        <div data-price="{n}"><p class="price">{p},00 RSD</p><p>6 rata od 1.150 RSD</p></div></article></li>''',
    Uspon: lambda n, p: f'''<article class="shop-product-card"><img src="https://i/{n}.webp"><h2 class="product-name">
        <a href="https://www.uspon.rs/artikal/tv-{n}"> TV {n} </a></h2><div class="price-holder"> {p},00 <span>rsd.</span>
        </div></article>''',
}
PAGING = {
    Ananas: '<p>1,234<!-- --> <!-- -->proizvoda</p><a href="/search?query=tv&amp;page=9">9</a>',
    Tehnomedia: "<p>Prikazano 1 do 2 od ukupno 326 (14 stranica)</p>",
    PcPractic: '<a href="/pretraga?q=tv&amp;page=36">36</a>',
    Uspon: '<span>UKUPNO: 53</span><a href="https://www.uspon.rs/search/tv?page=3">3</a>',
}
EXPECTED = {Ananas: (1234, 9), Tehnomedia: (326, 14), PcPractic: (None, 36), Uspon: (53, 3)}
PRODUCT = {"@graph": [{"@type": "Organization"}, {
    "@type": "Product", "name": "TV &#34;55&#34;", "description": "<p>Dobar<br />TV 060000000000</p>",
    "image": "https://i/1.png", "brand": {"name": "LG"},
    "offers": {"price": "119999", "priceCurrency": "RSD", "availability": "https://schema.org/OutOfStock"}}]}


def make(kind, body):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, text=body)

    shop = kind(PoliteClient(min_interval=0, transport=httpx.MockTransport(handle)))
    return shop, requests


def listing(kind):
    return CARDS[kind](1, "269.568") + CARDS[kind](2, "9.999") + PAGING[kind]


@pytest.mark.parametrize("kind", CARDS)
def test_search(kind):
    shop, _ = make(kind, listing(kind))
    result = asyncio.run(shop.search(SearchQuery(query="tv")))
    assert (result.total, result.pages) == EXPECTED[kind]
    assert [(i.title, i.price, i.currency) for i in result.items] == [("TV 1", 269568, "rsd"), ("TV 2", 9999, "rsd")]
    # An id from search must open the same address.
    first = result.items[0]
    assert first.url == shop.url + shop.product_path + first.id
    detail_shop, requests = make(kind, f'<script type="application/ld+json">{json.dumps(PRODUCT)}</script>')
    item = asyncio.run(detail_shop.details(first.id))
    assert str(requests[0].url) == first.url
    assert (item.title, item.price, item.in_stock) == ('TV "55"', 119999, False)
    assert item.description == "Dobar\nTV 060000000000"


@pytest.mark.parametrize("kind", CARDS)
def test_price_limits_in_euros_and_sort(kind):
    shop, _ = make(kind, listing(kind))
    result = asyncio.run(shop.search(SearchQuery(query="tv", price_to=100, currency="eur", sort="price_asc")))
    assert [i.price for i in result.items] == [9999]
    assert any("converted" in n for n in result.notes)
    assert any("page(s) read" in n for n in result.notes) == (not (shop.server_price and shop.server_sort))


@pytest.mark.parametrize("kind", CARDS)
def test_nothing_found_used_and_bad_id(kind):
    shop, requests = make(kind, "<html></html>")
    result = asyncio.run(shop.search(SearchQuery(query="zz")))
    assert (result.total, result.pages, result.items) == (0, 0, [])
    assert asyncio.run(shop.search(SearchQuery(query="tv", condition="used"))).items == []
    for bad in ("../korpa", "a?b=1", "a#b", "..", "https://x.rs/1"):
        with pytest.raises(ShopError):
            asyncio.run(shop.details(bad))
    assert len(requests) == 1


def test_page_past_the_end_is_empty():
    shop, _ = make(Tehnomedia, listing(Tehnomedia))
    assert asyncio.run(shop.search(SearchQuery(query="tv", page=15))).items == []


def test_reads_several_pages_until_the_last():
    requests = []

    def handle(request):
        page = int(request.url.params.get("page", 1))
        requests.append(page)
        return httpx.Response(200, text=CARDS[Uspon](page, f"{page}0.000") + '<a href="/search/tv?page=4">4</a>')

    def search(**kw):
        requests.clear()
        shop = Uspon(PoliteClient(min_interval=0, transport=httpx.MockTransport(handle)))
        return [i.price for i in asyncio.run(shop.search(SearchQuery(query="tv", **kw))).items], requests[:]

    assert search() == ([10000], [1])
    assert search(sort="price_desc") == ([30000, 20000, 10000], [1, 2, 3])
    assert search(page=3, max_pages=5) == ([30000, 40000], [3, 4])


def test_changed_markup_is_reported():
    shop, _ = make(Uspon, '<article class="shop-product-card">new design</article>')
    with pytest.raises(ShopError, match="changed"):
        asyncio.run(shop.search(SearchQuery(query="tv")))


def test_search_everywhere_survives_a_broken_shop(monkeypatch):
    good, _ = make(Tehnomedia, listing(Tehnomedia))
    bad = Uspon(PoliteClient(min_interval=0, transport=httpx.MockTransport(lambda r: httpx.Response(403))))
    monkeypatch.setattr(providers, "SHOPS", {"tehnomedia": good, "uspon": bad})
    answer = asyncio.run(providers.search_everywhere(SearchQuery(query="tv"), 1))
    assert [len(r.items) for r in answer.results] == [1]
    assert "403" in answer.errors["uspon"]
