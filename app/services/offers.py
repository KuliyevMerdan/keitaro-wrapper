"""Каталог офферов для автодополнения: держим в памяти, чтобы не ходить в API на каждую букву."""

import asyncio
import time
from typing import Any

from app.keitaro.client import Json


class OffersCatalog:
    def __init__(self, keitaro: Any, ttl_seconds: int = 300):
        self._keitaro = keitaro
        self._ttl = ttl_seconds
        self._items: list[Json] | None = None
        self._loaded_at = 0.0
        self._lock = asyncio.Lock()

    async def all(self, refresh: bool = False) -> list[Json]:
        async with self._lock:
            expired = time.monotonic() - self._loaded_at > self._ttl
            if refresh or self._items is None or expired:
                offers = await self._keitaro.list_offers()
                self._items = [o for o in offers if o.get("state") != "deleted"]
                self._loaded_at = time.monotonic()
            return self._items

    async def names(self) -> dict[int, str]:
        return {int(o["id"]): str(o.get("name") or "") for o in await self.all()}

    async def search(self, query: str, limit: int = 20) -> list[Json]:
        q = query.strip().lower()
        offers = await self.all()
        if not q:
            return offers[:limit]

        def rank(offer: Json) -> int | None:
            offer_id = str(offer.get("id", ""))
            name = str(offer.get("name") or "").lower()
            if offer_id == q:
                return 0
            if offer_id.startswith(q):
                return 1
            if name.startswith(q):
                return 2
            if q in name:
                return 3
            return None

        ranked = [(r, o) for o in offers if (r := rank(o)) is not None]
        ranked.sort(key=lambda pair: (pair[0], int(pair[1].get("id", 0))))
        return [o for _, o in ranked[:limit]]


class DictionariesCache:
    """Домены, группы кампаний и источники: на стенде только для чтения, незачем перечитывать на каждое открытие формы."""

    def __init__(self, keitaro: Any, ttl_seconds: int = 300):
        self._keitaro = keitaro
        self._ttl = ttl_seconds
        self._data: dict[str, list[Json]] | None = None
        self._loaded_at = 0.0
        self._lock = asyncio.Lock()

    async def get(self) -> dict[str, list[Json]]:
        async with self._lock:
            if self._data is None or time.monotonic() - self._loaded_at > self._ttl:
                domains, groups, sources = await asyncio.gather(
                    self._keitaro.list_domains(), self._keitaro.list_campaign_groups(), self._keitaro.list_traffic_sources()
                )
                self._data = {"domains": domains, "groups": groups, "traffic_sources": sources}
                self._loaded_at = time.monotonic()
            return self._data
