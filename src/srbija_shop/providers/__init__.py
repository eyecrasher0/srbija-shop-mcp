import asyncio

from ..browser import Browser
from ..http import PoliteClient, ShopError
from ..models import MultiSearchResult, SearchQuery
from .base import Shop
from .browser_shops import BrowserShop
from .kupujemprodajem import KupujemProdajem
from .cars import PolovniAutomobili
from .homes import CetiriZida
from .webshops import Ananas, PcPractic, Tehnomedia, Uspon

SHOPS: dict[str, Shop] = {
    kind.id: kind(PoliteClient()) for kind in (KupujemProdajem, Ananas, Tehnomedia, PcPractic, Uspon)
}
_browser = Browser()
SHOPS |= {
    shop_id: BrowserShop(shop_id, name, url, _browser) for shop_id, name, url in (
        ("gigatron", "Gigatron", "https://gigatron.rs"),
        ("eponuda", "ePonuda", "https://www.eponuda.com"),
        ("idealno", "Idealno", "https://www.idealno.rs"),
    )
}


CARS = PolovniAutomobili(PoliteClient())
HOMES = CetiriZida(PoliteClient())
SHOPS |= {CARS.id: CARS, HOMES.id: HOMES}


def describe_shops() -> list[dict[str, str]]:
    return [{"id": s.id, "name": s.name, "url": s.url, "access": "browser" if needs_browser(s) else "direct",
             "search_with": getattr(s, "search_with", "search_items")}
            for s in SHOPS.values()]


def needs_browser(shop: Shop) -> bool:
    return getattr(shop, "needs_browser", False)


def get_shop(shop_id: str) -> Shop:
    try:
        return SHOPS[shop_id]
    except KeyError:
        raise ShopError(f"Unknown shop '{shop_id}'. Available: {', '.join(SHOPS)}") from None


async def search_everywhere(query: SearchQuery, limit: int) -> MultiSearchResult:
    """First results from every shop that needs no browser. One broken shop does not spoil the rest."""
    shops = {k: s for k, s in SHOPS.items() if not needs_browser(s) and not hasattr(s, "search_with")}
    answers = await asyncio.gather(*(s.search(query) for s in shops.values()), return_exceptions=True)
    result = MultiSearchResult(results=[], errors={})
    for shop_id, answer in zip(shops, answers):
        if isinstance(answer, ShopError):
            result.errors[shop_id] = str(answer)
        elif isinstance(answer, BaseException):
            raise answer
        else:
            result.results.append(answer.model_copy(update={"items": answer.items[:limit]}))
    return result
