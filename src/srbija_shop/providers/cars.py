"""Polovni automobili, read from its public search and ad pages.

The site quietly drops filters it does not understand and then shows every car,
so the filters it reports back are always compared with the ones that were sent.
It also lists every paid ad before all others, even when sorting by price, so
sorted results are put in order here.
"""

import json
import math
import re
from urllib.parse import parse_qsl

from ..http import PoliteClient, ShopError
from ..models import CarQuery, Item, ItemDetails, SearchQuery, SearchResult
from ..text import hide_phones, plain, slug

BASE = "https://www.polovniautomobili.com"
_STATE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_SHORT = {"vw": "Volkswagen", "mercedes": "Mercedes Benz", "mercedes-benz": "Mercedes Benz"}
_FUEL = {"petrol": ["gasoline"], "diesel": ["diesel"], "lpg": ["gasolineLpg"], "cng": ["gasolineCng"],
         "hybrid": ["hybrid", "hybridGasoline", "hybridDiesel", "plugInHybrid"], "electric": ["electric"]}
_GEARBOX = {"manual": ["manual4Gears", "manual5Gears", "manual6Gears"], "automatic": ["automatic"]}
_BODY = {"wagon": "caravan", "convertible": "cabrioletOrRoadster"}
_REGION = {"belgrade": "belgrade", "vojvodina": "vojvodina", "kosovo": "kosovo", "central": "centralSerbia",
           "east": "easternSerbia", "south": "southernSerbia", "west": "westernSerbia"}
# sort: (field to compare, direction, filter that keeps only the beginning of the list)
_ORDER = {"price_asc": ("price", 1, "price_to"), "price_desc": ("price", -1, "price_from"),
          "mileage_asc": ("mileage", 1, "mileage_to"), "year_desc": ("year", -1, "year_from")}
_PAGES = 3
_HP = 1.35962  # horsepower in one kilowatt; the site filters by kW and shows rounded horsepower
_DETAILS = {
    "emissionClass": "Emisiona klasa", "drive": "Pogon", "doors": "Vrata", "seats": "Sedišta",
    "airCondition": "Klima", "color": "Boja", "registration": "Registrovan do", "damaged": "Oštećenje",
    "origin": "Poreklo", "trade": "Zamena", "country": "Zemlja", "equipment": "Oprema",
    "safety": "Sigurnost", "condition": "Stanje",
}


def _props(page: str) -> dict:
    match = _STATE.search(page)
    try:
        return json.loads(match[1])["props"]["pageProps"]
    except (TypeError, KeyError, ValueError) as error:
        raise ShopError("Polovni automobili changed its page format") from error


def _params(query: CarQuery) -> list[tuple[str, str]]:
    brand = query.brand.strip()
    single = {"brand": _SHORT.get(brand.lower(), brand), "priceFrom": query.price_from, "priceTo": query.price_to,
              "yearFrom": query.year_from, "yearTo": query.year_to, "mileageTo": query.mileage_to,
              "powerFrom": math.ceil((query.power_from - 0.5) / _HP) if query.power_from else None,
              "powerTo": math.floor((query.power_to + 0.5) / _HP) if query.power_to else None}
    many = {"model": [query.model.strip()] if query.model else [], "fuel": _FUEL.get(query.fuel, []),
            "gearBox": _GEARBOX.get(query.gearbox, []),
            "chassis": [_BODY.get(query.body, query.body)] if query.body else [],
            "regions": [_REGION[query.region]] if query.region else [],
            "damaged": ["notDamaged"] if query.undamaged else []}
    params = [(k, str(v)) for k, v in single.items() if v is not None]
    params += [(f"{k}[]", v) for k, values in many.items() for v in values]
    if query.sort != "default":
        params.append(("sort", query.sort))
    if query.page > 1:
        params.append(("page", str(query.page)))
    return params


def _check(sent: list[tuple[str, str]], applied: str) -> None:
    def normal(pairs) -> set[tuple[str, str]]:
        return {(re.sub(r"\[\d*\]$", "", k), slug(v)) for k, v in pairs}
    missing = dict(normal(sent) - normal(parse_qsl(applied)))
    if not missing:
        return
    if "brand" in missing:
        raise ShopError("Polovni automobili does not know this brand. Check the spelling, for example 'Škoda'")
    if "model" in missing:
        raise ShopError("Polovni automobili does not know this model of this brand. Try a shorter name, "
                        "for example 'Golf', or search without a model")
    raise ShopError(f"Polovni automobili did not apply these filters: {', '.join(sorted(missing))}")


def _paid(ad: dict) -> bool:
    return bool(ad.get("featuredSearch") or ad.get("featuredTopSearch"))


def _item(ad: dict) -> dict:
    price = ad.get("price") or None
    costs = ad.get("transparentCosts") or {}
    extra = [text for key, text in (("showBuyerRegistration", "registracija"),
                                    ("showExtraExpenses", "dodatni troškovi kupovine")) if costs.get(key)]
    facts = {
        "Marka": ad.get("brand"), "Model": ad.get("model"), "Godište": ad.get("year"),
        "Kilometraža": f"{ad['mileage']} km" if ad.get("mileage") is not None else None,
        "Gorivo": ad.get("fuel"), "Menjač": ad.get("gearBox"), "Karoserija": ad.get("chassis"),
        "Kubikaža": f"{ad['engineVolume']} cm3" if ad.get("engineVolume") else None,
        "Snaga": f"{ad['horsePower']} KS" if ad.get("horsePower") else None,
        "Oznake": ", ".join(ad.get("tags") or []),
    }
    return dict(
        shop=PolovniAutomobili.id, id=str(ad["id"]), title=hide_phones(plain(ad["title"])),
        price=price, currency="EUR" if price else None,
        price_text=" + ".join([f"{price} €", *extra]) if price else "Cena nije navedena",
        condition="new" if ad.get("conditionNew") else "used", location=ad.get("city"),
        promoted=_paid(ad),
        updated=ad.get("renewDate") or ad.get("updatedAt"), image=ad.get("imageMain"),
        url=f"{BASE}/auto-oglasi/{ad['id']}/{slug(ad['title']) or 'oglas'}",
        attributes={k: str(v) for k, v in facts.items() if v},
    )


class PolovniAutomobili:
    id = "polovniautomobili"
    name = "Polovni automobili"
    url = BASE
    search_with = "search_cars"

    def __init__(self, client: PoliteClient):
        self._client = client

    async def search(self, query: SearchQuery) -> SearchResult:
        raise ShopError("Polovni automobili is searched by brand, model and year: use search_cars")

    async def _results(self, params: list[tuple[str, str]]) -> dict:
        page = await self._client.get_text(BASE + "/auto-oglasi/pretraga", params)
        found = _props(page).get("searchResults") or {}
        if found.get("errorMessage"):
            raise ShopError("Polovni automobili did not accept this search")
        return found

    async def _in_order(self, query: CarQuery, first: dict) -> tuple[list[dict], list[str]]:
        """The true beginning of the sorted list, paid ads mixed in where they belong."""
        field, sign, bound_name = _ORDER[query.sort]

        def rank(ad: dict) -> float:
            return ad[field] * sign if ad.get(field) is not None else float("inf")

        ads, end = first["results"], None
        known = sorted((ad for ad in ads if ad.get(field) is not None), key=rank)
        if all(map(_paid, ads)) and first["pageCount"] > 1 and known:
            # Ordinary ads start on some later page. Search again only up to one of the paid ads.
            for ad in (known[min(7, len(known) - 1)], known[0]):
                params = _params(query.model_copy(update={bound_name: int(ad[field])}))
                found = await self._results(params)
                _check(params, found["deltaApiQuery"])
                if found["pageCount"] <= _PAGES:
                    end = ad[field]
                    break
            ads = list(found["results"])
            for page in range(2, min(found["pageCount"], _PAGES) + 1):
                ads += (await self._results([*params, ("page", str(page))]))["results"]
        ads = sorted({ad["id"]: ad for ad in ads}.values(), key=rank)
        if first["pageCount"] <= 1:
            return ads, []
        if end is None:
            ordinary = [ad[field] for ad in ads if not _paid(ad) and ad.get(field) is not None]
            end = ordinary[-1] if ordinary else None
        if end is None:
            return ads, ["The site lists paid ads first and no ordinary ads were reached: this may not be the real "
                         "beginning of the list. Add filters"]
        return ads, [f"The order is complete up to {field} {end}. To see what follows, search again from there "
                     "or add filters; do not rely on page 2"]

    async def find(self, query: CarQuery) -> SearchResult:
        params = _params(query)
        found = await self._results(params)
        # 'skoda' is understood, but resets sorting and page. Ask again with the site's own spelling.
        names = {k: v for k, v in parse_qsl(found.get("deltaApiQuery") or "")}
        exact = query.model_copy(update={"brand": names.get("brand", query.brand),
                                         "model": names.get("model[0]", query.model)})
        if exact != query and (query.sort != "default" or query.page > 1):
            params = _params(exact)
            found = await self._results(params)
        try:
            _check(params, found["deltaApiQuery"])
            ads, notes = found["results"], []
            if query.sort != "default" and any(map(_paid, ads)):
                if query.page == 1:
                    ads, notes = await self._in_order(exact, found)
                else:
                    notes = ["The site lists paid ads first, so cheaper or newer cars can be on later pages. "
                             "Use page 1 and narrower filters for a correct order"]
            return SearchResult(
                shop=self.id, total=found["totalItems"], page=found["page"], pages=found["pageCount"],
                items=[Item(**_item(ad)) for ad in ads], notes=notes)
        except (KeyError, TypeError, ValueError) as error:
            raise ShopError("Polovni automobili changed its search format") from error

    async def details(self, item_id: str) -> ItemDetails:
        if not re.fullmatch(r"[0-9]{1,12}", item_id):
            raise ShopError("Polovni automobili ids contain only digits")
        props = _props(await self._client.get_text(f"{BASE}/auto-oglasi/{item_id}/oglas"))
        ad = props.get("productData")
        if not ad or str(ad.get("id")) != item_id or ad.get("status") != "active":
            raise ShopError("This ad is no longer available")
        try:
            base = _item(ad)
            for key, label in _DETAILS.items():
                value = ad.get(key)
                if value and isinstance(value, (str, list)):
                    base["attributes"][label] = value if isinstance(value, str) else ", ".join(map(str, value))
            images = [i["fileName"] for i in ad.get("images") or []]
            base["image"] = base["image"] or next(iter(images), None)
            # Only the town is taken from contactDetails; names and phones stay out.
            base["location"] = ((props.get("contactDetails") or {}).get("address") or {}).get("city")
            return ItemDetails(**base, description=hide_phones(plain(ad.get("description") or "")),
                               images=images, price_fixed=bool(ad.get("priceFixed")))
        except (KeyError, TypeError, ValueError) as error:
            raise ShopError("Polovni automobili changed its ad format") from error
