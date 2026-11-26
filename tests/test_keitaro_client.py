import asyncio

import httpx
import pytest

from app.keitaro import KeitaroClient, KeitaroError


def make_client(handler, api_key="secret"):
    return KeitaroClient("https://kt.test/admin_api/v1", api_key, transport=httpx.MockTransport(handler))


def test_sends_api_key_and_paginates_campaigns():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.headers["Api-Key"], request.url.path, dict(request.url.params)))
        offset = int(request.url.params["offset"])
        page = [{"id": i} for i in range(offset, min(offset + 2, 3))]
        return httpx.Response(200, json=page)

    async def run():
        client = make_client(handler)
        try:
            return await client.list_campaigns(page_size=2)
        finally:
            await client.aclose()

    campaigns = asyncio.run(run())
    assert [c["id"] for c in campaigns] == [0, 1, 2]
    assert seen[0] == ("secret", "/admin_api/v1/campaigns", {"offset": "0", "limit": "2"})
    assert len(seen) == 2


def test_error_message_and_status_are_kept():
    def handler(request):
        return httpx.Response(422, json={"error": "name is required"})

    async def run():
        client = make_client(handler)
        try:
            await client.create_campaign({})
        finally:
            await client.aclose()

    with pytest.raises(KeitaroError) as info:
        asyncio.run(run())
    assert info.value.status_code == 422
    assert info.value.message == "name is required"


def test_missing_key_fails_before_request():
    def handler(request):  # pragma: no cover - не должен вызываться
        raise AssertionError("request sent without key")

    async def run():
        client = make_client(handler, api_key="")
        try:
            await client.list_offers()
        finally:
            await client.aclose()

    with pytest.raises(KeitaroError, match="KEITARO_API_KEY"):
        asyncio.run(run())
