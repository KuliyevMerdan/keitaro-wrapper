from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.services.offers import DictionariesCache, OffersCatalog


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_keitaro(request: Request) -> Any:
    return request.app.state.keitaro


def get_catalog(request: Request) -> OffersCatalog:
    return request.app.state.offers


def get_dictionaries(request: Request) -> DictionariesCache:
    return request.app.state.dictionaries


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


SessionDep = Annotated[AsyncSession, Depends(get_session)]
KeitaroDep = Annotated[Any, Depends(get_keitaro)]
CatalogDep = Annotated[OffersCatalog, Depends(get_catalog)]
DictionariesDep = Annotated[DictionariesCache, Depends(get_dictionaries)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
