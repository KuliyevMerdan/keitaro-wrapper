"""Keitaro в памяти: ведёт себя как учебный стенд, но без сети и без записей в его журнал."""

import copy
import itertools
from typing import Any

from app.keitaro.client import KeitaroError


class FakeKeitaro:
    def __init__(self) -> None:
        self.offers = {
            i: {"id": i, "name": f"Offer {i}", "state": "active"} for i in (101, 102, 103, 104, 105)
        }
        self.campaigns: dict[int, dict[str, Any]] = {}
        self.streams: dict[int, dict[str, Any]] = {}
        self.calls: list[tuple] = []
        self.fail_stream_type: str | None = None
        self._ids = itertools.count(1000)
        self._offer_link_ids = itertools.count(900000)

    def _not_found(self, what: str) -> KeitaroError:
        return KeitaroError(f"{what} not found", 404)

    # --- кампании ---

    async def list_campaigns(self) -> list[dict]:
        self.calls.append(("list_campaigns",))
        return [copy.deepcopy(c) for c in sorted(self.campaigns.values(), key=lambda c: -c["id"])]

    async def get_campaign(self, campaign_id: int) -> dict:
        self.calls.append(("get_campaign", campaign_id))
        if campaign_id not in self.campaigns:
            raise self._not_found("Campaign")
        return copy.deepcopy(self.campaigns[campaign_id])

    async def create_campaign(self, payload: dict) -> dict:
        self.calls.append(("create_campaign", payload))
        campaign_id = next(self._ids)
        self.campaigns[campaign_id] = {"id": campaign_id, "alias": f"alias{campaign_id}", "state": "active", **payload}
        return copy.deepcopy(self.campaigns[campaign_id])

    async def delete_campaign(self, campaign_id: int) -> None:
        self.calls.append(("delete_campaign", campaign_id))
        self.campaigns.pop(campaign_id, None)
        for stream_id in [s for s, v in self.streams.items() if v["campaign_id"] == campaign_id]:
            del self.streams[stream_id]

    # --- потоки ---

    def _link_offers(self, stream_id: int, offers: list[dict]) -> list[dict]:
        return [{"id": next(self._offer_link_ids), "stream_id": stream_id, "state": "active", **o} for o in offers]

    async def list_streams(self, campaign_id: int) -> list[dict]:
        self.calls.append(("list_streams", campaign_id))
        streams = [s for s in self.streams.values() if s["campaign_id"] == campaign_id]
        # Как и в Admin API, в списке нет вложенных офферов и фильтров
        return [
            {k: v for k, v in copy.deepcopy(s).items() if k not in ("offers", "filters")}
            for s in sorted(streams, key=lambda s: s["position"])
        ]

    async def get_stream(self, stream_id: int) -> dict:
        self.calls.append(("get_stream", stream_id))
        if stream_id not in self.streams:
            raise self._not_found("Stream")
        return copy.deepcopy(self.streams[stream_id])

    async def create_stream(self, payload: dict) -> dict:
        self.calls.append(("create_stream", payload))
        if self.fail_stream_type == payload.get("type"):
            raise KeitaroError("Internal error", 500, "POST", "/streams")
        stream_id = next(self._ids)
        stream = {"id": stream_id, "state": "active", "filters": [], **copy.deepcopy(payload)}
        stream["offers"] = self._link_offers(stream_id, payload.get("offers", []))
        self.streams[stream_id] = stream
        return copy.deepcopy(stream)

    async def update_stream(self, stream_id: int, payload: dict) -> dict:
        self.calls.append(("update_stream", stream_id, copy.deepcopy(payload)))
        stream = self.streams[stream_id]
        if "offers" in payload:
            stream["offers"] = self._link_offers(stream_id, payload["offers"])
        stream.update({k: v for k, v in payload.items() if k != "offers"})
        return copy.deepcopy(stream)

    # --- справочники ---

    async def list_offers(self) -> list[dict]:
        self.calls.append(("list_offers",))
        return [copy.deepcopy(o) for o in self.offers.values()]

    async def get_offer(self, offer_id: int) -> dict:
        self.calls.append(("get_offer", offer_id))
        if offer_id not in self.offers:
            raise self._not_found("Offer")
        return copy.deepcopy(self.offers[offer_id])

    async def list_domains(self) -> list[dict]:
        self.calls.append(("list_domains",))
        return [{"id": 1813, "name": "in.example.xyz"}]

    async def list_campaign_groups(self) -> list[dict]:
        self.calls.append(("list_campaign_groups",))
        return [{"id": 10332, "name": "FORTESTS"}]

    async def list_traffic_sources(self) -> list[dict]:
        self.calls.append(("list_traffic_sources",))
        return [{"id": 836, "name": "FORTESTS"}]

    def calls_named(self, name: str) -> list[tuple]:
        return [c for c in self.calls if c[0] == name]
