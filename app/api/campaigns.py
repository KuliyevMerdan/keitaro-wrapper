from fastapi import APIRouter, status
from sqlalchemy import select

from app.api.deps import CatalogDep, KeitaroDep, SessionDep, SettingsDep
from app.models import Campaign
from app.schemas import CampaignCreate, PinRequest, PushRequest, RebalanceRequest
from app.services import editor
from app.services.campaigns import NewCampaign, create_campaign
from app.services.shares import rebalance, validation_error

router = APIRouter(tags=["campaigns"])


@router.get("/campaigns")
async def list_campaigns(keitaro: KeitaroDep, session: SessionDep) -> list[dict]:
    campaigns = await keitaro.list_campaigns()
    ours = set(await session.scalars(select(Campaign.keitaro_id)))
    return [
        {
            "id": c.get("id"),
            "name": c.get("name"),
            "alias": c.get("alias"),
            "state": c.get("state"),
            "group_id": c.get("group_id"),
            "traffic_source_id": c.get("traffic_source_id"),
            "updated_at": c.get("updated_at"),
            "created_here": c.get("id") in ours,
        }
        for c in campaigns
    ]


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
async def create(body: CampaignCreate, keitaro: KeitaroDep, session: SessionDep, settings: SettingsDep) -> dict:
    return await create_campaign(keitaro, session, settings, NewCampaign(**body.model_dump()))


@router.get("/campaigns/{campaign_id}")
async def campaign_detail(campaign_id: int, keitaro: KeitaroDep, session: SessionDep, catalog: CatalogDep, settings: SettingsDep) -> dict:
    return await editor.campaign_view(keitaro, session, catalog, settings, campaign_id)


@router.get("/campaigns/{campaign_id}/history")
async def campaign_history(campaign_id: int, session: SessionDep) -> list[dict]:
    return await editor.history(session, campaign_id)


@router.post("/shares/rebalance")
async def rebalance_shares(body: RebalanceRequest) -> dict:
    """Пересчитать доли черновика. Ничего не сохраняет и в Keitaro не ходит."""
    rows = rebalance([o.to_row() for o in body.offers])
    return {
        "offers": [{"offer_id": r.offer_id, "share": r.share, "pinned": r.pinned, "removed": r.removed} for r in rows],
        "total": sum(r.share for r in rows if not r.removed),
        "error": validation_error(rows),
    }


@router.post("/campaigns/{campaign_id}/streams/{stream_id}/push")
async def push_stream(
    campaign_id: int, stream_id: int, body: PushRequest, keitaro: KeitaroDep, session: SessionDep, catalog: CatalogDep
) -> dict:
    base = {b.offer_id: b.share for b in body.base} if body.base is not None else None
    return await editor.push_stream(keitaro, session, catalog, campaign_id, stream_id, [o.to_row() for o in body.offers], base)


@router.put("/campaigns/{campaign_id}/streams/{stream_id}/offers/{offer_id}/pin", status_code=status.HTTP_204_NO_CONTENT)
async def pin_offer(campaign_id: int, stream_id: int, offer_id: int, body: PinRequest, session: SessionDep) -> None:
    await editor.set_pinned(session, campaign_id, stream_id, offer_id, body.pinned, body.share)
