"""Common result format shared by every shop."""

from typing import Literal

from pydantic import BaseModel, Field

Currency = Literal["rsd", "eur"]
Condition = Literal["new", "as-new", "used", "damaged"]
Sort = Literal["default", "price_asc", "price_desc"]


class SearchQuery(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    price_from: int | None = Field(None, ge=0)
    price_to: int | None = Field(None, ge=0)
    currency: Currency = "rsd"
    condition: Condition | None = None
    city: str | None = Field(None, max_length=100)
    sort: Sort = "default"
    page: int = Field(1, ge=1, le=1000)
    max_pages: int | None = Field(None, ge=1, le=5, description=(
        "How many pages to read. By default 1, or 3 when the shop cannot filter or sort by itself"))

    def pages_to_read(self, server_price: bool = False, server_sort: bool = False) -> int:
        narrowed = self.price_from is not None or self.price_to is not None
        if self.max_pages:
            return self.max_pages
        return 3 if narrowed and not server_price or self.sort != "default" and not server_sort else 1


class Item(BaseModel):
    shop: str
    id: str
    title: str
    price: float | None = Field(None, description="None when the seller gives no number")
    currency: str | None = None
    price_text: str = ""
    condition: str | None = None
    location: str | None = None
    category: str | None = None
    seller: str | None = Field(None, description="Company selling through a marketplace")
    wanted: bool = Field(False, description="True when the author wants to BUY this item")
    promoted: bool = Field(False, description="Paid placement, shown regardless of sorting")
    updated: str | None = None
    image: str | None = None
    url: str


class ItemDetails(Item):
    description: str = ""
    attributes: dict[str, str] = {}
    images: list[str] = []
    in_stock: bool | None = None
    price_fixed: bool = False
    seller_reviews_positive: int | None = None
    seller_reviews_negative: int | None = None


class SearchResult(BaseModel):
    shop: str
    total: int | None = Field(description="None when the shop does not say")
    page: int
    pages: int | None
    items: list[Item]
    notes: list[str] = Field([], description="Filters the shop could not apply fully")


class MultiSearchResult(BaseModel):
    results: list[SearchResult]
    errors: dict[str, str]
