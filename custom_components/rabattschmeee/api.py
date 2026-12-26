"""Abfrage der Online-Shops (Billa, Penny)."""
from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import quote

import aiohttp

from .logic import SHOPS, parse_rewe_product

_LOGGER = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "de-AT,de;q=0.9",
}


class ShopClient:
    """Sucht Produkte in den Online-Shops. Fehler eines Shops stoppen nicht die anderen."""

    def __init__(self, session: aiohttp.ClientSession, delay: float = 1.0) -> None:
        self._session = session
        self._delay = delay
        self._lock = asyncio.Lock()
        self.errors: dict[str, str] = {}

    async def search(self, shop: str, query: str, size: int = 20) -> list[dict[str, Any]]:
        info = SHOPS.get(shop)
        if not info or not query.strip():
            return []
        url = f"{info['base']}/api/product-discovery/products/search/{quote(query.strip())}?page=0&pageSize={size}"
        async with self._lock:  # Anfragen nacheinander und mit Pause, um die Shops zu schonen
            try:
                async with self._session.get(url, headers=HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status != 200:
                        self.errors[shop] = f"HTTP {resp.status}"
                        _LOGGER.debug("%s antwortete %s für %s", shop, resp.status, query)
                        return []
                    data = await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                self.errors[shop] = str(err) or err.__class__.__name__
                _LOGGER.debug("Fehler bei %s (%s): %s", shop, query, err)
                return []
            finally:
                await asyncio.sleep(self._delay)
        self.errors.pop(shop, None)
        out = []
        for p in data.get("results") or []:
            o = parse_rewe_product(p, shop)
            if o:
                out.append(o)
        return out
