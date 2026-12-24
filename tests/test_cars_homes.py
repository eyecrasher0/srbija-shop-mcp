import asyncio
import json

import httpx
import pytest

from srbija_shop import cli
from srbija_shop.http import PoliteClient, ShopError
from srbija_shop.models import CarQuery, HomeQuery
from srbija_shop.providers import describe_shops
from srbija_shop.providers.cars import PolovniAutomobili
from srbija_shop.providers.homes import CetiriZida, _choose

PLACES = {"beograd", "nis", "vracar-beograd", "crveni-krst-vracar-vracar-beograd", "zemun-opstina-beograd",
          "zemun-zemun-opstina-beograd", "palilula-opstina-beograd", "palilula-gradske-lokacije-nis"}
CAR = {"id": "7", "title": "Škoda Octavia", "price": 5000, "year": 2015, "mileage": 0, "brand": "Škoda",
       "transparentCosts": {"showBuyerRegistration": True}, "status": "active"}


def shop(kind, handler):
    seen = []

    def answer(request):
        seen.append(request.url)
        return httpx.Response(200, text=handler(request.url))
    return kind(PoliteClient(min_interval=0, transport=httpx.MockTransport(answer))), seen


def state(**props):
    return f'<script id="__NEXT_DATA__" type="x">{json.dumps({"props": {"pageProps": props}})}</script>'


def cars(applied):
    return state(searchResults={"totalItems": 1, "page": 1, "pageCount": 1, "results": [CAR], "deltaApiQuery": applied})


def test_car_search_repeats_with_the_sites_spelling():
    def site(url):
        exact = url.params["brand"] == "Škoda"
        return cars("brand=Škoda&fuel[0]=diesel&sort=" + ("price_asc" if exact else "basic"))
    polovni, seen = shop(PolovniAutomobili, site)
    result = asyncio.run(polovni.find(CarQuery(brand="skoda", fuel="diesel", sort="price_asc")))
    assert len(seen) == 2 and seen[1].params["fuel[]"] == "diesel"
    item = result.items[0]
    assert item.price_text == "5000 € + registracija" and item.attributes["Kilometraža"] == "0 km"
    assert item.url.endswith("/7/skoda-octavia")


@pytest.mark.parametrize("query, applied, message", [
    ({"brand": "Nope"}, "sort=basic", "brand"),
    ({"brand": "Audi", "model": "Golf"}, "brand=Audi", "model"),
    ({"brand": "Audi", "year_from": 2015}, "brand=Audi", "yearFrom"),
])
def test_dropped_car_filters_are_errors(query, applied, message):
    polovni, _ = shop(PolovniAutomobili, lambda url: cars(applied))
    with pytest.raises(ShopError, match=message):
        asyncio.run(polovni.find(CarQuery(**query)))


@pytest.mark.parametrize("paid", [2, 30])
def test_paid_cars_do_not_hide_cheaper_ones(paid):
    ads = [CAR | {"id": str(n), "price": 7000 + n, "featuredSearch": True} for n in range(paid)]
    ads += [CAR | {"id": str(100 + n), "price": 5000 + n * 100} for n in range(40)]

    def site(url):
        top, page = int(url.params.get("priceTo", 10**9)), int(url.params.get("page", 1))
        fit = [ad for ad in ads if ad["price"] <= top]
        return state(searchResults={
            "totalItems": len(fit), "page": page, "pageCount": -(-len(fit) // 25), "results": fit[page * 25 - 25:page * 25],
            "deltaApiQuery": "brand=Audi&sort=price_asc" + (f"&priceTo={top}" if top < 10**9 else "")})
    polovni, _ = shop(PolovniAutomobili, site)
    result = asyncio.run(polovni.find(CarQuery(brand="Audi", sort="price_asc")))
    prices = [i.price for i in result.items]
    assert prices[0] == 5000 and prices == sorted(prices) and "complete up to" in result.notes[0]


def test_power_is_sent_in_kilowatts():
    polovni, seen = shop(PolovniAutomobili, lambda url: cars("brand=Mazda&powerFrom=184&powerTo=191"))
    asyncio.run(polovni.find(CarQuery(brand="Mazda", power_from=250, power_to=260)))
    assert (seen[0].params["powerFrom"], seen[0].params["powerTo"]) == ("184", "191")


def test_car_details_hide_contacts():
    page = state(productData=CAR | {"description": "Zvati 064 123 45 67", "damaged": "Nije oštećen"},
                 contactDetails={"address": {"city": "Niš"}, "phones": {"cellphone": "0601112223"}})
    polovni, _ = shop(PolovniAutomobili, lambda url: page)
    text = (item := asyncio.run(polovni.details("7"))).model_dump_json()
    assert item.location == "Niš" and item.attributes["Oštećenje"] == "Nije oštećen"
    assert "0601112223" not in text and "123 45" not in text


@pytest.mark.parametrize("place, slug", [
    ("Niš", "nis"), ("Vračar", "vracar-beograd"), ("Vračar, Beograd", "vracar-beograd"),
    ("zemun", "zemun-opstina-beograd"), ("Palilula, Niš", "palilula-gradske-lokacije-nis"),
])
def test_places(place, slug):
    assert _choose(place, PLACES) == slug


def test_unclear_and_unknown_places():
    with pytest.raises(ShopError, match="several"):
        _choose("Palilula", PLACES)
    with pytest.raises(ShopError, match="no place"):
        _choose("Atlantida", PLACES)


def homes_page(title):
    url = "https://www.4zida.rs/prodaja-stanova/vracar-beograd/dvosoban-stan/abc1"
    row = {"url": url, "item": {"name": "Breza", "offers": {"price": 100000}, "itemOffered": {
        "floorSize": {"value": 50}, "numberOfRooms": 2}}}
    data = {"@type": "ItemList", "itemListElement": [row, row]}
    return (f"<h1>{title}</h1><p>1.403 oglasa</p><p>Vračar, Beograd</p>"
            f'<script type="application/ld+json">{json.dumps(data)}</script>')


def test_home_search():
    sitemap = "".join(f"<loc>https://www.4zida.rs/prodaja-kuca/{p}</loc>" for p in PLACES)
    zida, seen = shop(CetiriZida, lambda url: sitemap if "sitemap" in url.path else homes_page("Stanovi Vračar"))
    result = asyncio.run(zida.find(HomeQuery(place="Vračar", rooms_from=2, rooms_to=3, price_to=120000, area_from=40)))
    params = seen[1].params
    assert seen[1].path == "/prodaja-stanova/vracar-beograd"
    assert params.get_list("struktura") == ["dvosoban", "dvoiposoban", "trosoban"]
    assert (params["jeftinije_od"], params["vece_od"]) == ("120000eur", "40m2")
    assert result.total == 1403 and len(result.items) == 1
    assert result.items[0].location == "Vračar, Beograd" and result.items[0].attributes["Cena po m²"] == "2000 €"

    lost, _ = shop(CetiriZida, lambda url: sitemap if "sitemap" in url.path else homes_page("Stanovi | Srbija"))
    with pytest.raises(ShopError, match="did not accept"):
        asyncio.run(lost.find(HomeQuery(place="Niš")))
    with pytest.raises(ShopError, match="only for apartments"):
        asyncio.run(zida.find(HomeQuery(kind="land", rooms_from=2)))


def test_home_details_hide_phone():
    url = "https://www.4zida.rs/izdavanje-stanova/nis/dvosoban-stan/abc1"
    data = {"@graph": [{"@type": "RealEstateListing", "url": url, "name": "Stan"}, {"@type": "Offer", "price": 300}]}
    page = (f'<script type="application/ld+json">{json.dumps(data)}</script><section><strong>O stanu</strong><ul>'
            '<li>Novo</li><li>50m²</li></ul></section><div test-data="rich-text-description"><p>Lep stan.<br>Zovite '
            '<button>061625****</button></p></div>')
    zida, _ = shop(CetiriZida, lambda _: page)
    item = asyncio.run(zida.details("izdavanje-stanova/nis/dvosoban-stan/abc1"))
    assert item.description == "Lep stan.\nZovite" and item.attributes == {"O stanu": "Novo; 50m²"}
    assert item.price_text == "300 € mesečno"
    with pytest.raises(ShopError):
        asyncio.run(zida.details("../agenti/x"))


def test_shops_and_cli_know_the_new_searches():
    assert {s["id"]: s["search_with"] for s in describe_shops()}["4zida"] == "search_homes"
    args = cli.parser().parse_args(["homes", "--place", "Niš", "--rooms-from", "1.5", "--deal", "rent"])
    assert (args.rooms_from, args.deal) == (1.5, "rent")
