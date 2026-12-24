"""4zida, read from its public pages along the address rules in https://www.4zida.rs/llms.txt"""

import json
import re

from bs4 import BeautifulSoup

from ..http import PoliteClient, ShopError
from ..models import HomeQuery, Item, ItemDetails, SearchQuery, SearchResult
from ..text import hide_phones, slug

BASE = "https://www.4zida.rs"
_KIND = {"apartment": "stanova", "house": "kuca", "office": "poslovnih-prostora",
         "land": "placeva", "garage": "garaza-i-parkinga"}
_SORT = {"price_asc": "najjeftiniji", "price_desc": "najskuplji", "newest": "najnoviji",
         "area_asc": "najmanji", "area_desc": "najveci"}
_ROOMS = {0.5: "garsonjera", 1: "jednosoban", 1.5: "jednoiposoban", 2: "dvosoban", 2.5: "dvoiposoban",
          3: "trosoban", 3.5: "troiposoban", 4: "cetvorosoban", 4.5: "cetvoroiposoban-i-vise"}
_AD = re.compile(r"(?:prodaja|izdavanje|novogradnja)[a-z-]*(?:/[a-z0-9-]+){2,6}")


def _rooms(query: HomeQuery) -> list[str]:
    if query.rooms_from is None and query.rooms_to is None:
        return []
    if query.kind != "apartment":
        raise ShopError("Rooms can be chosen only for apartments")
    low, high = min(query.rooms_from or 0, 4.5), query.rooms_to or 99
    names = [name for size, name in _ROOMS.items() if low <= size <= high]
    if not names:
        raise ShopError("rooms_from is larger than rooms_to")
    return names


def _schema(soup: BeautifulSoup) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        for node in data.get("@graph", [data]) if isinstance(data, dict) else []:
            if isinstance(node.get("@type"), str):
                found.setdefault(node["@type"], node)
    return found


def _names(page: str, soup: BeautifulSoup) -> dict[str, str]:
    """Full place names by their address part, for example 'vracar-beograd': 'Vračar, Beograd'"""
    names = [s for s in soup.stripped_strings if "," in s and len(s) < 150]
    for titles in re.findall(r'\\"placeTitles\\":\[([^\]]*)\]', page):
        names.append(titles.replace('\\"', "").replace(",", ", "))
    return {slug(name): name for name in names}


def _place(ad_url: str, names: dict[str, str]) -> str:
    part = ad_url.removeprefix(BASE).strip("/").split("/")[1]
    return names.get(part) or part.replace("-", " ").title()


def _choose(place: str, slugs: set[str]) -> str:
    """'Vračar' -> 'vracar-beograd', 'Palilula, Niš' -> 'palilula-gradske-lokacije-nis'"""
    words = slug(place).split("-")
    if "-".join(words) in slugs:
        return "-".join(words)
    for size in range(len(words), 0, -1):
        head, rest = "-".join(words[:size]), words[size:]
        found = {s for s in slugs if s.startswith(head + "-")
                 and all(w in s[len(head) + 1:].split("-") for w in rest)}
        # Districts inside another match are dropped: the wider place is meant.
        found = sorted(s for s in found if not any(s.endswith("-" + o) for o in found))
        if len(found) == 1:
            return found[0]
        if found:
            raise ShopError(f"There are several places called '{place}', add the city: {'; '.join(found[:10])}")
    raise ShopError(f"4zida has no place '{place}'. Try the name of the city or municipality")


class CetiriZida:
    id = "4zida"
    name = "4zida"
    url = BASE
    search_with = "search_homes"

    def __init__(self, client: PoliteClient):
        self._client = client
        self._places: set[str] = set()

    async def search(self, query: SearchQuery) -> SearchResult:
        raise ShopError("4zida is searched by place, area and rooms: use search_homes")

    async def _slug(self, place: str) -> str:
        if not self._places:
            sitemap = await self._client.get_text(BASE + "/sitemap/ads/searches/places.xml")
            self._places = set(re.findall(r"<loc>https://www\.4zida\.rs/[a-z-]+/([a-z0-9-]+)</loc>", sitemap))
            if not self._places:
                raise ShopError("4zida changed its list of places")
        return _choose(place, self._places)

    async def find(self, query: HomeQuery) -> SearchResult:
        unit = "a" if query.kind == "land" else "m2"
        params = [("struktura", name) for name in _rooms(query)]
        for key, value, suffix in (("skuplje_od", query.price_from, "eur"), ("jeftinije_od", query.price_to, "eur"),
                                   ("vece_od", query.area_from, unit), ("manje_od", query.area_to, unit)):
            if value is not None:
                params.append((key, f"{value}{suffix}"))
        if query.sort != "default":
            params.append(("sortiranje", _SORT[query.sort]))
        if query.page > 1:
            params.append(("strana", str(query.page)))
        address = f"{BASE}/{'prodaja' if query.deal == 'sale' else 'izdavanje'}-{_KIND[query.kind]}"
        if query.place:
            address += "/" + await self._slug(query.place)
        page = await self._client.get_text(address, params or None)
        soup = BeautifulSoup(page, "html.parser")
        listing, title = _schema(soup).get("ItemList"), soup.h1.get_text() if soup.h1 else ""
        if listing is None:
            raise ShopError("4zida changed its search format")
        if query.place and "Srbija" in title:
            raise ShopError(f"4zida did not accept the place '{query.place}'")
        total = re.search(r"([\d.]+) oglas", soup.get_text().replace("\xa0", " "))
        names = _names(page, soup)
        try:
            items = {}
            for row in listing["itemListElement"]:
                item = self._item(row, names, query.deal)
                items.setdefault(item.id, item)
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise ShopError("4zida changed its search format") from error
        if query.sort != "default":  # paid ads are inserted without regard to sorting
            items = dict(sorted(items.items(), key=lambda pair: pair[1].promoted))
        return SearchResult(shop=self.id, total=int(total[1].replace(".", "")) if total else None,
                            page=query.page, pages=None, items=list(items.values()))

    def _item(self, row: dict, names: dict[str, str], deal: str) -> Item:
        ad, home = row["item"], row["item"].get("itemOffered") or {}
        price = (ad.get("offers") or {}).get("price") or None
        area = (home.get("floorSize") or {}).get("value")
        facts = {"Površina": f"{area} m²" if area else None, "Sobe": home.get("numberOfRooms"),
                 "Cena po m²": f"{round(price / area)} €" if price and area and deal == "sale" else None}
        return Item(
            shop=self.id, id=row["url"].removeprefix(BASE).strip("/"), title=hide_phones(ad["name"]),
            price=price, currency="EUR" if price else None,
            price_text=f"{price} €{' mesečno' if deal == 'rent' else ''}" if price else "Cena nije navedena",
            location=_place(row["url"], names), promoted="/novogradnja/" in row["url"],
            image=(ad.get("image") or {}).get("url"), url=row["url"],
            attributes={k: str(v) for k, v in facts.items() if v})

    async def details(self, item_id: str) -> ItemDetails:
        if not _AD.fullmatch(item_id):
            raise ShopError("Use the id exactly as search_homes returned it")
        url = f"{BASE}/{item_id}"
        page = await self._client.get_text(url)
        soup = BeautifulSoup(page, "html.parser")
        schema = _schema(soup)
        ad, offer = schema.get("RealEstateListing"), schema.get("Offer") or {}
        if ad is None or not ad.get("url", "").endswith(item_id.rsplit("/", 1)[1]):
            raise ShopError("This ad is no longer available, or it is a new building page: open its link")
        photos = next((n["image"] for n in schema.values() if isinstance(n.get("image"), list)), [])
        attributes = {}
        for section in soup.find_all("section"):
            title, rows = section.find("strong"), section.find_all("li")
            if title and rows:
                attributes[title.get_text(strip=True)] = hide_phones("; ".join(r.get_text(strip=True) for r in rows))
        text = soup.find(attrs={"test-data": "rich-text-description"})
        if text:
            for hidden in text.find_all(["button", "label", "input"]):
                hidden.decompose()
            for line in text.find_all(["br", "p"]):
                line.append("\n") if line.name == "p" else line.replace_with("\n")
        main = (schema.get("ImageObject") or {}).get("url")
        images = [*filter(None, [main]), *(i for i in photos if isinstance(i, str))]
        price = offer.get("price") or None
        rent = item_id.startswith("izdavanje")
        return ItemDetails(
            shop=self.id, id=item_id, title=hide_phones(ad["name"]), price=price, currency="EUR" if price else None,
            price_text=f"{price} €{' mesečno' if rent else ''}" if price else "Cena nije navedena",
            location=_place(url, _names(page, soup)), url=url, image=main,
            description=hide_phones((text.get_text() if text else ad.get("description") or "").strip()),
            attributes=attributes, images=images)
