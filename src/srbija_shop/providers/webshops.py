"""Ordinary web shops: a page of product cards plus schema.org data on product pages."""

import json
import re
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from ..http import PoliteClient, ShopError
from ..models import Item, ItemDetails, SearchQuery, SearchResult
from ..text import plain, rsd

EUR_RSD = 117  # The dinar is kept close to this rate; used only for price limits given in euros.


def _nothing(shop_id: str, query: SearchQuery, note: str) -> SearchResult:
    return SearchResult(shop=shop_id, total=0, page=query.page, pages=0, items=[], notes=[note])


def limits(query: SearchQuery) -> tuple[int | None, int | None, list[str]]:
    """Price limits in dinars and notes about them."""
    notes = ["City was ignored: this is an online shop"] if query.city else []
    rate = EUR_RSD if query.currency == "eur" else 1
    low = None if query.price_from is None else query.price_from * rate
    high = None if query.price_to is None else query.price_to * rate
    if rate != 1 and (low is not None or high is not None):
        notes.append(f"Price limits converted at about {EUR_RSD} RSD for 1 EUR")
    return low, high, notes


def narrow(items: list[Item], query: SearchQuery, low: int | None, high: int | None, notes: list[str],
           read: int, server_price: bool = False, server_sort: bool = False) -> list[Item]:
    """Do on one page what the shop did not do itself."""
    if low is not None or high is not None:
        items = [i for i in items if i.price is not None
                 and (low is None or i.price >= low) and (high is None or i.price <= high)]
        if not server_price:
            notes.append(f"Price limits were applied to the {read} page(s) read; further pages may have more")
    if query.sort != "default" and not server_sort:
        sign = 1 if query.sort == "price_asc" else -1
        items = sorted(items, key=lambda i: (i.price is None, (i.price or 0) * sign))
        notes.append(f"Sorted within the {read} page(s) read")
    return items


def product_details(shop, item_id: str, url: str, product: dict) -> ItemDetails:
    """Convert a schema.org Product."""
    try:
        offer = product.get("offers") or {}
        if isinstance(offer, list):
            offer = offer[0] if offer else {}
        price = float(offer.get("price") or offer.get("lowPrice") or 0) or None
        images = product.get("image") or []
        images = [images] if isinstance(images, (str, dict)) else images
        images = [i.get("url") or i.get("contentUrl") if isinstance(i, dict) else i for i in images]
        images = [i for i in images if i]
        brand = product.get("brand")
        brand = brand.get("name") if isinstance(brand, dict) else brand
        stock = str(offer.get("availability") or "").rsplit("/", 1)[-1]
        category = product.get("category")
        return ItemDetails(
            shop=shop.id, id=item_id, url=url, title=plain(product["name"]), condition="new",
            price=price, currency=str(offer.get("priceCurrency") or "RSD").lower() if price else None,
            price_text=f"{price:,.0f} RSD".replace(",", ".") if price else "",
            category=category if isinstance(category, str) else None,
            image=images[0] if images else None, images=images,
            description=plain(product.get("description") or ""),
            attributes={"Brend": brand} if brand else {},
            in_stock=(stock in ("InStock", "LimitedAvailability", "OnlineOnly")) if stock else None,
        )
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ShopError(f"{shop.name} changed its product page format") from error


class WebShop:
    id: str
    name: str
    url: str
    card: str  # CSS selector of a product card
    product_path: str  # what precedes the item id in a product address
    id_pattern = r"[\w.%+-]+"
    server_sort = False
    server_price = False

    def __init__(self, client: PoliteClient):
        self._client = client

    # What differs between shops.
    def request(self, query: SearchQuery, low: int | None, high: int | None) -> tuple[str, dict]:
        raise NotImplementedError

    def parse_card(self, card: Tag) -> dict:
        """Return title, href, price and optionally image, category, seller."""
        raise NotImplementedError

    def paging(self, page: BeautifulSoup, count: int) -> tuple[int | None, int | None]:
        """Return total items and number of pages, None when the shop does not say."""
        raise NotImplementedError

    # What is common.
    async def search(self, query: SearchQuery) -> SearchResult:
        if query.condition not in (None, "new"):
            return _nothing(self.id, query, "This shop sells new goods only")
        low, high, notes = limits(query)
        found: dict[str, Item] = {}
        read = 0
        wanted = query.pages_to_read(self.server_price, self.server_sort)
        for number in range(query.page, query.page + wanted):
            url, params = self.request(query.model_copy(update={"page": number}), low, high)
            page = BeautifulSoup(await self._client.get_text(url, params), "html.parser")
            try:
                items = [self._item(card) for card in page.select(self.card)]
                total, pages = self.paging(page, len(items))
            except (AttributeError, KeyError, TypeError, ValueError) as error:
                raise ShopError(f"{self.name} changed its search page format") from error
            read += 1
            if pages is not None and number > pages:
                break  # Some shops repeat the last page forever.
            found |= {i.id: i for i in items if i.id not in found}
            if not items or number == pages:
                break
        items = narrow(list(found.values()), query, low, high, notes, read, self.server_price, self.server_sort)
        return SearchResult(shop=self.id, total=total, page=query.page, pages=pages, items=items, notes=notes)

    def _item(self, card: Tag) -> Item:
        found = self.parse_card(card)
        url = urljoin(self.url, found.pop("href"))
        path = urlsplit(url).path
        if not path.startswith(self.product_path):
            raise ValueError("unexpected product address")
        price = found["price"]
        return Item(shop=self.id, id=path.removeprefix(self.product_path), url=url, condition="new",
                    currency="rsd" if price else None, price_text=f"{price:,} RSD".replace(",", ".") if price else "",
                    **found)

    async def details(self, item_id: str) -> ItemDetails:
        if not re.fullmatch(self.id_pattern, item_id) or ".." in item_id:
            raise ShopError(f"Use an id returned by {self.name} search")
        url = self.url + self.product_path + item_id
        page = BeautifulSoup(await self._client.get_text(url), "html.parser")
        product = _product(page)
        if product is None:
            raise ShopError(f"{self.name} has no product data on this page")
        return product_details(self, item_id, url, product)


def _product(page: BeautifulSoup) -> dict | None:
    for script in page.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "", strict=False)
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data])
        for node in nodes:
            kind = node.get("@type") if isinstance(node, dict) else None
            if kind == "Product" or isinstance(kind, list) and "Product" in kind:
                return node
    return None


def _last_page(page: BeautifulSoup, name: str) -> int:
    numbers = (re.search(rf"[?&]{name}=(\d+)", a["href"]) for a in page.select("a[href]"))
    return max((int(n[1]) for n in numbers if n), default=1)


class Ananas(WebShop):
    id = "ananas"
    name = "Ananas"
    url = "https://ananas.rs"
    card = "li.ais-Hits-item"
    product_path = "/proizvod/"
    id_pattern = r"[\w.%+-]+/\d+"

    def request(self, query, low, high):
        return self.url + "/search", {"query": query.query} | ({"page": query.page} if query.page > 1 else {})

    def parse_card(self, card):
        price = next(s for s in reversed(card.select("span")) if re.match(r"[\d.]+\s*RSD", s.get_text()))
        seller = card.select_one('[data-testid="product-card-merchant-name"]')
        return dict(title=card.select_one('[data-testid="product-card-title"]').get_text(strip=True),
                    href=card.a["href"], price=rsd(price.get_text()),
                    seller=seller.get_text(strip=True) if seller else None)

    def paging(self, page, count):
        total = re.search(r"([\d.,]+)\s+proizvoda", page.get_text(" "))
        return (int(re.sub(r"\D", "", total[1])) if total and count else None if count else 0,
                _last_page(page, "page") if count else 0)


class Tehnomedia(WebShop):
    id = "tehnomedia"
    name = "Tehnomedia"
    url = "https://www.tehnomedia.rs"
    card = "article.tm-product-single"
    product_path = "/proizvod/"
    server_sort = server_price = True

    def request(self, query, low, high):
        params = {"rec": query.query, "sort": {"price_asc": "CR", "price_desc": "CO"}.get(query.sort, "REL")}
        if low is not None:
            params["priceFrom"] = low
        if high is not None:
            params["priceTo"] = high
        if query.page > 1:
            params["strana"] = query.page
        return self.url + "/search/find.html", params

    def parse_card(self, card):
        link = card.select_one("a.product-link")
        image = card.select_one(".product-image img")
        price = card.select_one(".tm-product-price")
        return dict(title=link.get_text(strip=True), href=link["href"],
                    price=rsd(price.get_text()) if price else None, image=image["src"] if image else None,
                    category=card.select_one(".product-category").get_text(strip=True))

    def paging(self, page, count):
        label = re.search(r"ukupno\s+(\d+)\s+\((\d+)", page.get_text(" "))
        return (int(label[1]), int(label[2])) if label else (count, 1 if count else 0)


class PcPractic(WebShop):
    id = "pcpractic"
    name = "PC Practic"
    url = "https://pcpractic.rs"
    card = "article:has([data-price])"
    product_path = "/p/"
    server_sort = server_price = True

    def request(self, query, low, high):
        params: dict = {"q": query.query}
        if low is not None or high is not None:
            params["price"] = [low or 0, 99_999_999 if high is None else high]  # lower, then upper
        if query.sort != "default":
            params["sort"] = query.sort.replace("_", "-")
        if query.page > 1:
            params["page"] = query.page
        return self.url + "/pretraga", params

    def parse_card(self, card):
        link = card.select_one("h3 a")
        price = card.select_one("[data-price] .price")
        return dict(title=link.get_text().strip(), href=link["href"],
                    price=rsd(price.get_text()) if price else None, image=card.img["src"] if card.img else None)

    def paging(self, page, count):
        return (None if count else 0, _last_page(page, "page") if count else 0)


class Uspon(WebShop):
    id = "uspon"
    name = "Uspon"
    url = "https://www.uspon.rs"
    card = "article.shop-product-card"
    product_path = "/artikal/"

    def request(self, query, low, high):
        return f"{self.url}/search/{quote(query.query, safe='')}", {"page": query.page} if query.page > 1 else {}

    def parse_card(self, card):
        link = card.select_one(".product-name a")
        price = card.select_one(".price-holder")
        return dict(title=link.get_text(strip=True), href=link["href"],
                    price=rsd(price.get_text()) if price else None, image=card.img["src"] if card.img else None)

    def paging(self, page, count):
        total = re.search(r"UKUPNO:\s*(\d+)", page.get_text(" "))
        return (int(total[1]) if total else None if count else 0, _last_page(page, "page") if count else 0)
