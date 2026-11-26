from fastapi import APIRouter, Query

from app.api.deps import CatalogDep, DictionariesDep, SettingsDep

router = APIRouter(tags=["catalog"])


@router.get("/settings")
async def app_settings(settings: SettingsDep) -> dict:
    return {
        "campaign_prefix": settings.campaign_prefix,
        "keitaro_url": settings.keitaro_url,
        "api_key_set": bool(settings.keitaro_api_key),
        "defaults": {
            "domain_id": settings.default_domain_id,
            "group_id": settings.default_group_id,
            "traffic_source_id": settings.default_traffic_source_id,
        },
        "geo_redirect_url": settings.geo_redirect_url,
    }


@router.get("/offers")
async def search_offers(catalog: CatalogDep, q: str = "", limit: int = Query(20, ge=1, le=200), refresh: bool = False) -> list[dict]:
    if refresh:
        await catalog.all(refresh=True)
    offers = await catalog.search(q, limit)
    return [{"id": o.get("id"), "name": o.get("name"), "state": o.get("state")} for o in offers]


@router.get("/dictionaries")
async def dictionaries(cache: DictionariesDep) -> dict:
    data = await cache.get()
    return {key: [{"id": i.get("id"), "name": i.get("name")} for i in items] for key, items in data.items()}
