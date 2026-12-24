"""Polite HTTP client: honest name, one request at a time, short in-memory cache."""

import asyncio
import time

import httpx

USER_AGENT = "srbija-shop-mcp/0.3 (personal shopping assistant)"


class ShopError(Exception):
    """A problem worth showing to the user as is."""


class NotFound(ShopError):
    pass


class PoliteClient:
    def __init__(self, *, min_interval: float = 1.5, cache_seconds: float = 300,
                 transport: httpx.AsyncBaseTransport | None = None):
        self._min_interval = min_interval
        self._cache_seconds = cache_seconds
        self._transport = transport
        self._cache: dict[str, tuple[float, str]] = {}
        self._lock = asyncio.Lock()
        self._last = float("-inf")

    async def get_text(self, url: str, params: dict | list[tuple[str, str]] | None = None) -> str:
        key = str(httpx.URL(url, params=params) if params else httpx.URL(url))
        async with self._lock:
            now = time.monotonic()
            self._cache = {k: v for k, v in self._cache.items() if now - v[0] < self._cache_seconds}
            if key in self._cache:
                return self._cache[key][1]
            await asyncio.sleep(max(0, self._last + self._min_interval - now))
            try:
                async with httpx.AsyncClient(
                    headers={"User-Agent": USER_AGENT}, timeout=20,
                    follow_redirects=True, transport=self._transport,
                ) as client:
                    response = await client.get(key)
            except httpx.HTTPError as error:
                raise ShopError(f"Site did not respond: {type(error).__name__}") from error
            finally:
                self._last = time.monotonic()
            if response.status_code == 404:
                raise NotFound("Not found, it may have been removed")
            if response.status_code in (403, 429):
                raise ShopError(
                    f"The site refused the request (HTTP {response.status_code}). Try again later.")
            if response.status_code != 200:
                raise ShopError(f"The site answered HTTP {response.status_code}")
            self._cache[key] = (time.monotonic(), response.text)
            return response.text
