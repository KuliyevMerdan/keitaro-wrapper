from fastapi import APIRouter

from app.api import campaigns, catalog

router = APIRouter(prefix="/api")
router.include_router(catalog.router)
router.include_router(campaigns.router)
