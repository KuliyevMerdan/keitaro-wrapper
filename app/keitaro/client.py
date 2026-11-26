"""Тонкий асинхронный клиент Keitaro Admin API (/admin_api/v1).

Возвращает ответы API как есть (dict / list[dict]): поля те же, что в документации Keitaro.
"""

from typing import Any

import httpx

Json = dict[str, Any]


class KeitaroError(Exception):
    def __init__(self, message: str, status_code: int | None = None, method: str = "", path: str = ""):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.method = method
        self.path = path


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text.strip()[:300] or response.reason_phrase
    if isinstance(body, dict):
        for key in ("error", "message", "detail", "errors"):
            if body.get(key):
                return str(body[key])
    return str(body)[:300]


def _as_list(data: Any) -> list[Json]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("data", "items", "rows"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


class KeitaroClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 20.0, transport: httpx.AsyncBaseTransport | None = None):
        self._api_key = api_key
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Api-Key": api_key, "Accept": "application/json"},
            timeout=timeout,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, *, json: Any = None, params: dict | None = None) -> Any:
        if not self._api_key:
            raise KeitaroError("Не задан KEITARO_API_KEY: добавьте ключ в .env и перезапустите сервер")
        try:
            response = await self._http.request(method, path, json=json, params=params)
        except httpx.HTTPError as exc:
            raise KeitaroError(f"Keitaro недоступен: {exc}", method=method, path=path) from exc
        if response.status_code >= 400:
            raise KeitaroError(_error_message(response), response.status_code, method, path)
        if not response.content:
            return None
        return response.json()

    # --- кампании ---

    async def list_campaigns(self, page_size: int = 100) -> list[Json]:
        result: list[Json] = []
        offset = 0
        while True:
            page = _as_list(await self._request("GET", "/campaigns", params={"offset": offset, "limit": page_size}))
            result.extend(page)
            if len(page) < page_size:
                return result
            offset += page_size

    async def get_campaign(self, campaign_id: int) -> Json:
        return await self._request("GET", f"/campaigns/{campaign_id}")

    async def create_campaign(self, payload: Json) -> Json:
        return await self._request("POST", "/campaigns", json=payload)

    async def delete_campaign(self, campaign_id: int) -> None:
        await self._request("DELETE", f"/campaigns/{campaign_id}")

    # --- потоки ---

    async def list_streams(self, campaign_id: int) -> list[Json]:
        return _as_list(await self._request("GET", f"/campaigns/{campaign_id}/streams"))

    async def get_stream(self, stream_id: int) -> Json:
        return await self._request("GET", f"/streams/{stream_id}")

    async def create_stream(self, payload: Json) -> Json:
        return await self._request("POST", "/streams", json=payload)

    async def update_stream(self, stream_id: int, payload: Json) -> Json:
        return await self._request("PUT", f"/streams/{stream_id}", json=payload)

    # --- справочники (только чтение) ---

    async def list_offers(self) -> list[Json]:
        return _as_list(await self._request("GET", "/offers"))

    async def get_offer(self, offer_id: int) -> Json:
        return await self._request("GET", f"/offers/{offer_id}")

    async def list_domains(self) -> list[Json]:
        return _as_list(await self._request("GET", "/domains"))

    async def list_campaign_groups(self) -> list[Json]:
        return _as_list(await self._request("GET", "/groups", params={"type": "campaigns"}))

    async def list_traffic_sources(self) -> list[Json]:
        return _as_list(await self._request("GET", "/traffic_sources"))
