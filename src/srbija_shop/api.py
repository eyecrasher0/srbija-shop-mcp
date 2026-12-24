"""REST API for programs on this computer. Interactive docs are at /docs."""

import os
from typing import Annotated

import uvicorn
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from pydantic import Field

from .http import NotFound, ShopError
from .models import CarQuery, HomeQuery, ItemDetails, MultiSearchResult, SearchQuery, SearchResult
from .providers import CARS, HOMES, describe_shops, get_shop, search_everywhere

app = FastAPI(title="Srbija Shop API", version="0.3.0")


@app.exception_handler(ShopError)
async def shop_error(_: Request, error: ShopError) -> JSONResponse:
    return JSONResponse({"error": str(error)}, status_code=404 if isinstance(error, NotFound) else 502)


@app.get("/shops")
async def shops() -> list[dict[str, str]]:
    return describe_shops()


class EverywhereQuery(SearchQuery):
    limit: int = Field(5, ge=1, le=20)


@app.get("/search")
async def search_all(query: Annotated[EverywhereQuery, Query()]) -> MultiSearchResult:
    return await search_everywhere(query, query.limit)


@app.get("/cars")
async def cars(query: Annotated[CarQuery, Query()]) -> SearchResult:
    return await CARS.find(query)


@app.get("/homes")
async def homes(query: Annotated[HomeQuery, Query()]) -> SearchResult:
    return await HOMES.find(query)


@app.get("/shops/{shop}/search")
async def search(shop: str, query: Annotated[SearchQuery, Query()]) -> SearchResult:
    return await get_shop(shop).search(query)


@app.get("/shops/{shop}/items/{item_id:path}")
async def item(shop: str, item_id: str) -> ItemDetails:
    return await get_shop(shop).details(item_id)


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SRBIJA_SHOP_PORT", "8787")))


if __name__ == "__main__":
    main()
