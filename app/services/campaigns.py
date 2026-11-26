"""Создание кампании: кампания + поток «страны → Google» + поток с оффером."""

from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.keitaro.client import Json, KeitaroError
from app.models import Campaign, Operation
from app.services.countries import parse_countries
from app.services.errors import NotFound, ServiceError


@dataclass
class NewCampaign:
    name: str
    geo: str | list[str]
    offer_id: int
    domain_id: int | None = None
    group_id: int | None = None
    traffic_source_id: int | None = None


def with_prefix(name: str, prefix: str) -> str:
    name = name.strip()
    if not name:
        raise ServiceError("Укажите название кампании")
    return name if name.startswith(prefix) else prefix + name


def geo_stream_payload(campaign_id: int, countries: list[str], redirect_url: str) -> Json:
    return {
        "campaign_id": campaign_id,
        "name": f"Geo {', '.join(countries)} → Google",
        "type": "regular",
        "position": 1,
        "schema": "redirect",
        "action_type": "http",
        "action_payload": redirect_url,
        "filters": [{"name": "country", "mode": "accept", "payload": countries}],
    }


def offer_stream_payload(campaign_id: int, offer_id: int) -> Json:
    return {
        "campaign_id": campaign_id,
        "name": "Офферы",
        "type": "default",
        "position": 2,
        "schema": "landings",
        "offers": [{"offer_id": offer_id, "share": 100, "state": "active"}],
    }


async def create_campaign(keitaro: Any, session: AsyncSession, settings: Settings, data: NewCampaign) -> dict[str, Any]:
    name = with_prefix(data.name, settings.campaign_prefix)
    countries = parse_countries(data.geo)

    try:
        offer = await keitaro.get_offer(data.offer_id)
    except KeitaroError as exc:
        if exc.status_code == 404:
            raise NotFound(f"Оффер {data.offer_id} не найден в Keitaro") from exc
        raise

    domain_id = data.domain_id or settings.default_domain_id
    group_id = data.group_id or settings.default_group_id
    traffic_source_id = data.traffic_source_id or settings.default_traffic_source_id

    campaign = await keitaro.create_campaign(
        {
            "name": name,
            "type": "position",
            "domain_id": domain_id,
            "group_id": group_id,
            "traffic_source_id": traffic_source_id,
        }
    )
    campaign_id = int(campaign["id"])

    # Без обоих потоков кампания бесполезна: если поток не создался, удаляем и кампанию.
    try:
        geo_stream = await keitaro.create_stream(geo_stream_payload(campaign_id, countries, settings.geo_redirect_url))
        offer_stream = await keitaro.create_stream(offer_stream_payload(campaign_id, data.offer_id))
    except KeitaroError:
        with suppress(KeitaroError):
            await keitaro.delete_campaign(campaign_id)
        raise

    session.add(
        Campaign(
            keitaro_id=campaign_id,
            name=campaign.get("name", name),
            alias=campaign.get("alias"),
            countries=countries,
            offer_id=data.offer_id,
            geo_stream_id=geo_stream.get("id"),
            offer_stream_id=offer_stream.get("id"),
            domain_id=domain_id,
            group_id=group_id,
            traffic_source_id=traffic_source_id,
        )
    )
    session.add(
        Operation(
            campaign_keitaro_id=campaign_id,
            stream_id=offer_stream.get("id"),
            action="create_campaign",
            details={"name": name, "countries": countries, "offer_id": data.offer_id, "offer_name": offer.get("name")},
        )
    )
    await session.commit()

    return {
        "id": campaign_id,
        "name": campaign.get("name", name),
        "alias": campaign.get("alias"),
        "countries": countries,
        "offer": {"id": data.offer_id, "name": offer.get("name")},
        "streams": {"geo": geo_stream.get("id"), "offers": offer_stream.get("id")},
        "admin_url": settings.campaign_admin_url(campaign_id),
    }
