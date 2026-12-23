from ..http import PoliteClient, ShopError
from .base import Shop
from .kupujemprodajem import KupujemProdajem

SHOPS: dict[str, Shop] = {shop.id: shop for shop in (KupujemProdajem(PoliteClient()),)}


def get_shop(shop_id: str) -> Shop:
    try:
        return SHOPS[shop_id]
    except KeyError:
        raise ShopError(f"Unknown shop '{shop_id}'. Available: {', '.join(SHOPS)}") from None
