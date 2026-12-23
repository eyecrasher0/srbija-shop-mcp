"""KupujemProdajem, read from its public HTML pages.

The site's /api/ is closed in robots.txt and is not used here. Seller names,
phone numbers and account ids are deliberately never copied into results.
"""

import html
import json
import re
import unicodedata

from ..http import PoliteClient, ShopError
from ..models import Item, ItemDetails, SearchQuery, SearchResult

BASE = "https://www.kupujemprodajem.com"
_STATE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_ORDER = {"price_asc": "price", "price_desc": "price desc"}
_PHONE = re.compile(r"(?<![\w.])(?:\+|00)?\d(?:[ \t/.\-()]{0,3}\d){7,13}(?!\w)")


def _state(page: str) -> dict:
    match = _STATE.search(page)
    try:
        return json.loads(match[1])["props"]["initialReduxState"]
    except (TypeError, KeyError, ValueError) as error:
        raise ShopError("KupujemProdajem changed its page format") from error


def _fold(text: str) -> str:
    text = text.casefold().replace("đ", "dj")
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def _hide_phones(text: str) -> str:
    def replace(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match[0])
        return "[phone hidden]" if digits.startswith(("0", "381")) else match[0]
    return _PHONE.sub(replace, text)


def _plain(text: str) -> str:
    text = re.sub(r"<br\s*/?>|</p>", "\n", text, flags=re.I)
    return _hide_phones(html.unescape(re.sub(r"<[^>]+>", "", text))).strip()


def _number(value) -> int | None:
    digits = re.sub(r"\D", "", str(value or ""))
    return int(digits) if digits else None


def _image(url: str | None) -> str | None:
    return url if url and not url.endswith("undefined") else None


def _item(ad: dict) -> dict:
    price = ad.get("priceNumber") or None
    return dict(
        shop=KupujemProdajem.id,
        id=str(ad["id"]),
        title=_plain(ad["name"]),
        price=price,
        currency=(ad.get("currencyAcronym") or None) if price else None,
        price_text=ad.get("priceText") or "",
        condition=ad.get("conditionId") or None,
        location=ad.get("location") or None,
        category=" / ".join(filter(None, (ad.get("categoryName"), ad.get("groupName")))) or None,
        wanted=ad.get("type") == "buy",
        promoted=bool(ad.get("isTopSearch")),
        updated=ad.get("postedRaw") or None,
        image=_image(ad.get("smallImage")),
        url=BASE + ad["adUrl"],
    )


class KupujemProdajem:
    id = "kupujemprodajem"
    name = "KupujemProdajem"
    url = BASE

    def __init__(self, client: PoliteClient):
        self._client = client
        self._cities: dict[str, int] = {}

    async def _city_id(self, city: str) -> int:
        if not self._cities:
            state = _state(await self._client.get_text(BASE + "/"))
            self._cities = {_fold(c["name"]): c["id"] for c in state["location"]["byId"].values()}
        try:
            return self._cities[_fold(city.strip())]
        except KeyError:
            raise ShopError(f"KupujemProdajem has no city '{city}'") from None

    async def search(self, query: SearchQuery) -> SearchResult:
        params: dict = {"keywords": query.query}
        if query.price_from is not None:
            params["priceFrom"] = query.price_from
        if query.price_to is not None:
            params["priceTo"] = query.price_to
        if query.price_from is not None or query.price_to is not None:
            params["currency"] = query.currency
        if query.condition:
            params["condition"] = query.condition
        if query.city:
            params["locationId"] = await self._city_id(query.city)
        if query.sort in _ORDER:
            params["order"] = _ORDER[query.sort]
        if query.page > 1:
            params["page"] = query.page
        found = _state(await self._client.get_text(BASE + "/pretraga", params))["search"]
        try:
            return SearchResult(
                shop=self.id, total=found["total"], page=found["page"], pages=found["pages"],
                items=[Item(**_item(found["byId"][str(i)])) for i in found["adsIds"]],
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ShopError("KupujemProdajem changed its search format") from error

    async def details(self, item_id: str) -> ItemDetails:
        if not re.fullmatch(r"[0-9]{1,12}", item_id):
            raise ShopError("KupujemProdajem ids contain only digits")
        # The site redirects any slug to the ad's real address.
        ads = _state(await self._client.get_text(f"{BASE}/x/x/x/oglas/{item_id}"))["ad"]["byId"]
        if item_id not in ads:
            raise ShopError("This ad is no longer available")
        ad = ads[item_id]
        try:
            user = ad.get("user") or {}
            images = [p.get("original") for p in ad.get("photos") or []]
            base = _item(ad)
            base["image"] = base["image"] or next(filter(None, images), None)
            return ItemDetails(
                **base,
                description=_plain(ad.get("description") or ""),
                attributes={
                    a["displayName"]: ", ".join(map(str, a.get("values") or []))
                    for section in ad.get("adAttributes") or []
                    for a in section.get("attributes") or []
                },
                images=[i for i in images if i],
                price_fixed=bool(ad.get("isPriceFixed")),
                seller_reviews_positive=_number(user.get("reviewsPositive")),
                seller_reviews_negative=_number(user.get("reviewsNegative")),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ShopError("KupujemProdajem changed its ad format") from error
