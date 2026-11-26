from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Campaign(Base):
    """Кампания, созданная через обёртку. Источник правды — Keitaro, здесь то, что ушло при создании."""

    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    keitaro_id: Mapped[int] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    alias: Mapped[str | None] = mapped_column(String(64))
    countries: Mapped[list[str]] = mapped_column(JSON)
    offer_id: Mapped[int]
    geo_stream_id: Mapped[int | None]
    offer_stream_id: Mapped[int | None]
    domain_id: Mapped[int]
    group_id: Mapped[int]
    traffic_source_id: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StreamOffer(Base):
    """То, чего нет в Keitaro: закреплена ли доля оффера и какие офферы удалены (чтобы их можно было вернуть)."""

    __tablename__ = "stream_offers"
    __table_args__ = (UniqueConstraint("stream_id", "offer_id", name="uq_stream_offers_stream_offer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_keitaro_id: Mapped[int] = mapped_column(index=True)
    stream_id: Mapped[int] = mapped_column(index=True)
    offer_id: Mapped[int]
    pinned: Mapped[bool] = mapped_column(default=False)
    removed: Mapped[bool] = mapped_column(default=False)
    last_share: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Operation(Base):
    """Журнал действий обёртки: создание кампании, добавление и удаление офферов, смена долей."""

    __tablename__ = "operations"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_keitaro_id: Mapped[int] = mapped_column(index=True)
    stream_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
