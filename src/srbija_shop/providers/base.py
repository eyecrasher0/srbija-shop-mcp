from typing import Protocol

from ..models import ItemDetails, SearchQuery, SearchResult


class Shop(Protocol):
    """Implement this and add the class to providers/__init__.py to support a new shop."""

    id: str
    name: str
    url: str

    async def search(self, query: SearchQuery) -> SearchResult: ...

    async def details(self, item_id: str) -> ItemDetails: ...
