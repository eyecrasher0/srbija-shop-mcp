import asyncio

from ..http import PoliteClient, ShopError
from ..models import MultiSearchResult, SearchQuery
from .base import Shop
from .kupujemprodajem import KupujemProdajem
from .webshops import Ananas, PcPractic, Tehnomedia, Uspon

SHOPS: dict[str, Shop] = {
    kind.id: kind(PoliteClient()) for kind in (KupujemProdajem, Ananas, Tehnomedia, PcPractic, Uspon)
}


def get_shop(shop_id: str) -> Shop:
    try:
        return SHOPS[shop_id]
    except KeyError:
        raise ShopError(f"Unknown shop '{shop_id}'. Available: {', '.join(SHOPS)}") from None


async def search_everywhere(query: SearchQuery, limit: int) -> MultiSearchResult:
    """First results from every shop. One broken shop does not spoil the rest."""
    answers = await asyncio.gather(*(s.search(query) for s in SHOPS.values()), return_exceptions=True)
    result = MultiSearchResult(results=[], errors={})
    for shop_id, answer in zip(SHOPS, answers):
        if isinstance(answer, ShopError):
            result.errors[shop_id] = str(answer)
        elif isinstance(answer, BaseException):
            raise answer
        else:
            result.results.append(answer.model_copy(update={"items": answer.items[:limit]}))
    return result
