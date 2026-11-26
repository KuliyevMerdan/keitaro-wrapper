import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import router as api_router
from app.config import Settings, get_settings
from app.db import make_engine, make_sessionmaker
from app.keitaro import KeitaroClient, KeitaroError
from app.services.errors import ServiceError
from app.services.offers import DictionariesCache, OffersCatalog

STATIC_DIR = Path(__file__).parent / "static"
NO_CACHE = {"Cache-Control": "no-cache"}  # браузер перепроверяет файл по ETag и не показывает старую версию
log = logging.getLogger("keitaro_wrapper")


class StaticFilesNoCache(StaticFiles):
    def file_response(self, *args: Any, **kwargs: Any):
        response = super().file_response(*args, **kwargs)
        response.headers.update(NO_CACHE)
        return response


def create_app(settings: Settings | None = None, keitaro: Any = None) -> FastAPI:
    """keitaro — готовый клиент (в тестах подставляется фейковый); по умолчанию настоящий KeitaroClient."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        client = keitaro or KeitaroClient(settings.keitaro_api_base, settings.keitaro_api_key, settings.keitaro_timeout)
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.keitaro = client
        app.state.offers = OffersCatalog(client, settings.offers_cache_ttl)
        app.state.dictionaries = DictionariesCache(client, settings.offers_cache_ttl)
        try:
            yield
        finally:
            if keitaro is None:
                await client.aclose()
            await engine.dispose()

    app = FastAPI(title="Keitaro wrapper", lifespan=lifespan)
    app.state.settings = settings
    app.include_router(api_router)
    app.mount("/static", StaticFilesNoCache(directory=STATIC_DIR), name="static")

    @app.exception_handler(ServiceError)
    async def service_error(_: Request, exc: ServiceError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(KeitaroError)
    async def keitaro_error(_: Request, exc: KeitaroError) -> JSONResponse:
        log.warning("Keitaro %s %s -> %s: %s", exc.method, exc.path, exc.status_code, exc.message)
        if exc.status_code in (401, 403):
            message = "Keitaro не принял API-ключ. Проверьте KEITARO_API_KEY в .env"
        elif exc.status_code:
            message = f"Keitaro ответил {exc.status_code}: {exc.message}"
        else:
            message = exc.message
        status_code = 404 if exc.status_code == 404 else 400 if exc.status_code in (400, 422) else 502
        return JSONResponse({"detail": message}, status_code=status_code)

    @app.get("/", include_in_schema=False)
    async def page_create() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE)

    @app.get("/campaigns", include_in_schema=False)
    async def page_campaigns() -> FileResponse:
        return FileResponse(STATIC_DIR / "campaigns.html", headers=NO_CACHE)

    @app.get("/campaigns/{campaign_id}", include_in_schema=False)
    async def page_editor(campaign_id: int) -> FileResponse:
        return FileResponse(STATIC_DIR / "editor.html", headers=NO_CACHE)

    return app


app = create_app()
