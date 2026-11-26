"""Редактор кампании: показать потоки с офферами и отправить в Keitaro новый состав оффера/долей."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.keitaro.client import Json, KeitaroError
from app.models import Operation, StreamOffer
from app.services.errors import Conflict, NotFound, ServiceError
from app.services.offers import OffersCatalog
from app.services.shares import ShareRow, rebalance, validation_error

OFFER_SCHEMAS = {"landings"}


async def _get_campaign(keitaro: Any, campaign_id: int) -> Json:
    try:
        return await keitaro.get_campaign(campaign_id)
    except KeitaroError as exc:
        if exc.status_code == 404:
            raise NotFound(f"Кампания {campaign_id} не найдена в Keitaro") from exc
        raise


async def _get_stream(keitaro: Any, campaign_id: int, stream_id: int) -> Json:
    try:
        stream = await keitaro.get_stream(stream_id)
    except KeitaroError as exc:
        if exc.status_code == 404:
            raise NotFound(f"Поток {stream_id} не найден в Keitaro") from exc
        raise
    if int(stream.get("campaign_id", -1)) != campaign_id:
        raise NotFound(f"Поток {stream_id} не относится к кампании {campaign_id}")
    return stream


async def _full_streams(keitaro: Any, campaign_id: int) -> list[Json]:
    streams = await keitaro.list_streams(campaign_id)
    full = []
    for stream in streams:
        # В списке потоков офферов и фильтров может не быть: тогда дочитываем поток целиком
        if "offers" in stream and "filters" in stream:
            full.append(stream)
        else:
            full.append(await keitaro.get_stream(int(stream["id"])))
    return sorted(full, key=lambda s: (s.get("position") or 0, s.get("id") or 0))


def _offer_rows(stream: Json, local: dict[int, StreamOffer], names: dict[int, str]) -> list[dict[str, Any]]:
    rows = []
    present = set()
    for item in stream.get("offers") or []:
        offer_id = int(item["offer_id"])
        present.add(offer_id)
        settings = local.get(offer_id)
        rows.append(
            {
                "offer_id": offer_id,
                "name": names.get(offer_id, f"Оффер #{offer_id}"),
                "share": int(item.get("share") or 0),
                "state": item.get("state", "active"),
                "pinned": bool(settings and settings.pinned),
                "removed": False,
            }
        )
    # Удалённые через обёртку офферы показываем в конце, чтобы их можно было вернуть
    for offer_id, settings in local.items():
        if settings.removed and offer_id not in present:
            rows.append(
                {
                    "offer_id": offer_id,
                    "name": names.get(offer_id, f"Оффер #{offer_id}"),
                    "share": 0,
                    "state": None,  # в Keitaro его нет; «удалён» видно по removed
                    "pinned": settings.pinned,
                    "removed": True,
                    "last_share": settings.last_share,
                }
            )
    return rows


def _stream_view(stream: Json, local: dict[int, StreamOffer], names: dict[int, str]) -> dict[str, Any]:
    editable = stream.get("schema") in OFFER_SCHEMAS
    return {
        "id": int(stream["id"]),
        "name": stream.get("name"),
        "type": stream.get("type"),
        "schema": stream.get("schema"),
        "position": stream.get("position"),
        "state": stream.get("state"),
        "action_type": stream.get("action_type"),
        "action_payload": stream.get("action_payload"),
        "filters": stream.get("filters") or [],
        "editable": editable,
        "offers": _offer_rows(stream, local, names) if editable else [],
    }


async def _local_settings(session: AsyncSession, stream_ids: list[int]) -> dict[int, dict[int, StreamOffer]]:
    if not stream_ids:
        return {}
    result = await session.scalars(select(StreamOffer).where(StreamOffer.stream_id.in_(stream_ids)))
    by_stream: dict[int, dict[int, StreamOffer]] = {}
    for row in result:
        by_stream.setdefault(row.stream_id, {})[row.offer_id] = row
    return by_stream


async def campaign_view(keitaro: Any, session: AsyncSession, catalog: OffersCatalog, settings: Settings, campaign_id: int) -> dict[str, Any]:
    campaign = await _get_campaign(keitaro, campaign_id)
    streams = await _full_streams(keitaro, campaign_id)
    names = await catalog.names()
    local = await _local_settings(session, [int(s["id"]) for s in streams])
    return {
        "campaign": {
            "id": int(campaign["id"]),
            "name": campaign.get("name"),
            "alias": campaign.get("alias"),
            "state": campaign.get("state"),
            "domain_id": campaign.get("domain_id"),
            "group_id": campaign.get("group_id"),
            "traffic_source_id": campaign.get("traffic_source_id"),
        },
        "admin_url": settings.campaign_admin_url(campaign_id),
        "streams": [_stream_view(s, local.get(int(s["id"]), {}), names) for s in streams],
    }


def _shares_of(offers: list[Json]) -> dict[int, int]:
    return {int(o["offer_id"]): int(o.get("share") or 0) for o in offers or []}


async def push_stream(
    keitaro: Any,
    session: AsyncSession,
    catalog: OffersCatalog,
    campaign_id: int,
    stream_id: int,
    rows: list[ShareRow],
    base: dict[int, int] | None,
) -> dict[str, Any]:
    """Отправить черновик потока в Keitaro.

    rows — весь черновик, включая удалённые офферы. base — состав потока, каким его видел пользователь:
    если в Keitaro за это время что-то поменялось, не перетираем чужие правки.
    """
    stream = await _get_stream(keitaro, campaign_id, stream_id)
    if stream.get("schema") not in OFFER_SCHEMAS:
        raise ServiceError("В этом потоке нет офферов: он работает по схеме редиректа")

    current = {int(o["offer_id"]): o for o in stream.get("offers") or []}
    if base is not None and base != _shares_of(list(current.values())):
        raise Conflict("Поток изменился в Keitaro, пока вы его редактировали. Обновите страницу и повторите")

    rows = rebalance(rows)
    error = validation_error(rows)
    if error:
        raise ServiceError(error)

    names = await catalog.names()
    unknown = [r.offer_id for r in rows if not r.removed and r.offer_id not in current and r.offer_id not in names]
    if unknown:
        raise NotFound(f"Офферы не найдены в Keitaro: {', '.join(map(str, unknown))}")

    offers_payload = [
        {"offer_id": r.offer_id, "share": r.share, "state": current.get(r.offer_id, {}).get("state", "active")}
        for r in rows
        if not r.removed
    ]
    updated = await keitaro.update_stream(stream_id, {"offers": offers_payload})

    existing = (await _local_settings(session, [stream_id])).get(stream_id, {})
    for r in rows:
        record = existing.pop(r.offer_id, None)
        if record is None and r.removed and r.offer_id not in current:
            continue  # добавили и тут же удалили в черновике — в Keitaro его не было, помнить незачем
        if record is None:
            record = StreamOffer(campaign_keitaro_id=campaign_id, stream_id=stream_id, offer_id=r.offer_id)
            session.add(record)
        record.pinned = r.pinned
        record.removed = r.removed
        record.last_share = r.share if not r.removed else int(current.get(r.offer_id, {}).get("share") or record.last_share or 0)
    for leftover in existing.values():  # оффер выкинули из черновика совсем
        await session.delete(leftover)

    before = _shares_of(list(current.values()))
    after = {r.offer_id: r.share for r in rows if not r.removed}
    session.add(
        Operation(
            campaign_keitaro_id=campaign_id,
            stream_id=stream_id,
            action="update_offers",
            details={
                "added": sorted(set(after) - set(before)),
                "removed": sorted(set(before) - set(after)),
                "before": {str(k): v for k, v in before.items()},
                "after": {str(k): v for k, v in after.items()},
            },
        )
    )
    await session.commit()

    # PUT возвращает поток целиком; лишний GET — лишняя строка в журнале стенда
    fresh = updated if isinstance(updated, dict) and "offers" in updated else await keitaro.get_stream(stream_id)
    local = (await _local_settings(session, [stream_id])).get(stream_id, {})
    return _stream_view(fresh, local, names)


async def set_pinned(session: AsyncSession, campaign_id: int, stream_id: int, offer_id: int, pinned: bool, share: int) -> None:
    """Закрепление — локальная настройка обёртки, в Keitaro его нет, поэтому сохраняем сразу."""
    record = await session.scalar(select(StreamOffer).where(StreamOffer.stream_id == stream_id, StreamOffer.offer_id == offer_id))
    if record is None:
        record = StreamOffer(campaign_keitaro_id=campaign_id, stream_id=stream_id, offer_id=offer_id, last_share=share)
        session.add(record)
    record.pinned = pinned
    await session.commit()


async def history(session: AsyncSession, campaign_id: int, limit: int = 50) -> list[dict[str, Any]]:
    result = await session.scalars(
        select(Operation).where(Operation.campaign_keitaro_id == campaign_id).order_by(Operation.id.desc()).limit(limit)
    )
    return [
        {"id": op.id, "action": op.action, "stream_id": op.stream_id, "details": op.details, "created_at": op.created_at.isoformat() if op.created_at else None}
        for op in result
    ]
