"""Shops that admit only real browsers: the user's own browser reads them."""

import re
from urllib.parse import urlsplit

from ..browser import Browser
from ..http import ShopError
from ..models import Item, ItemDetails, SearchQuery, SearchResult
from .webshops import _nothing, limits, narrow, product_details


class BrowserShop:
    needs_browser = True

    def __init__(self, shop_id: str, name: str, url: str, browser: Browser):
        self.id, self.name, self.url, self._browser = shop_id, name, url, browser

    async def search(self, query: SearchQuery) -> SearchResult:
        if query.condition not in (None, "new"):
            return _nothing(self.id, query, "This shop sells new goods only")
        if query.page > 1:
            return _nothing(self.id, query, "This shop always starts from page 1; use max_pages to read more")
        low, high, notes = limits(query)
        data = await self._browser.read(self.url + "/", {
            "mode": "search", "query": query.query, "pages": query.pages_to_read()})
        if data.get("lost") is True:
            raise ShopError(f"{self.name} did not open its search page. Ask the user to look at the browser tab.")
        found = data.get("items")
        if not isinstance(found, list):
            raise ShopError("The browser extension sent an unexpected answer")
        items = [item for raw in found[:300] if (item := self._item(raw))]
        if not items:
            notes.append("The shop says it found nothing" if data.get("nothing") is True else
                         "No products recognised, which does not mean there are none; check the open browser tab")
        read = data.get("read") if isinstance(data.get("read"), int) else 1
        if data.get("more") is True:
            notes.append(f"There are more pages; {read} read")
        return SearchResult(shop=self.id, total=None, page=1, pages=None,
                            items=narrow(items, query, low, high, notes, read), notes=notes)

    def _item(self, raw) -> Item | None:
        try:
            url, title, price = str(raw["url"]), str(raw["title"])[:300], int(raw["price"])
            image = raw.get("image")
        except (AttributeError, KeyError, TypeError, ValueError):
            return None
        if not url.startswith(self.url + "/") or price <= 0:
            return None
        return Item(shop=self.id, id=urlsplit(url).path.lstrip("/"), title=title, url=url, condition="new",
                    price=price, currency="rsd", price_text=f"{price:,} RSD".replace(",", "."),
                    image=image if isinstance(image, str) else None)

    async def details(self, item_id: str) -> ItemDetails:
        if not re.fullmatch(r"[\w.%+-][\w.%+/-]*", item_id) or ".." in item_id:
            raise ShopError(f"Use an id returned by {self.name} search")
        url = f"{self.url}/{item_id}"
        product = (await self._browser.read(url, {"mode": "item"})).get("product")
        if not isinstance(product, dict):
            raise ShopError(f"{self.name} has no product data on this page; open {url} to see it")
        return product_details(self, item_id, url, product)
