import asyncio

from alembic import command
from sqlalchemy import create_engine, inspect

from tests.conftest import alembic_config


def create(client, **overrides):
    body = {"name": "campaign1", "geo": "mx, au", "offer_id": 101, **overrides}
    return client.post("/api/campaigns", json=body)


def offer_stream(view):
    return next(s for s in view["streams"] if s["editable"])


def push(client, campaign_id, stream, offers, base="auto"):
    if base == "auto":
        base = [{"offer_id": o["offer_id"], "share": o["share"]} for o in stream["offers"] if not o["removed"]]
    return client.post(f"/api/campaigns/{campaign_id}/streams/{stream['id']}/push", json={"offers": offers, "base": base})


def rows(stream):
    return [{k: o[k] for k in ("offer_id", "share", "pinned", "removed")} for o in stream["offers"]]


# ---------- создание кампании ----------


def test_create_campaign_builds_two_streams(client, keitaro):
    response = create(client)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["name"] == "test_kuliyev_campaign1"
    assert data["countries"] == ["MX", "AU"]
    assert data["admin_url"] == f"https://keitaro.test/admin/#!/campaign.editor/{data['id']}"

    campaign = keitaro.campaigns[data["id"]]
    assert (campaign["domain_id"], campaign["group_id"], campaign["traffic_source_id"]) == (1813, 10332, 836)

    geo, offers = sorted((s for s in keitaro.streams.values()), key=lambda s: s["position"])
    assert geo["type"] == "regular" and geo["schema"] == "redirect"
    assert geo["action_type"] == "http" and geo["action_payload"] == "https://google.com"
    assert geo["filters"] == [{"name": "country", "mode": "accept", "payload": ["MX", "AU"]}]
    assert offers["type"] == "default" and offers["schema"] == "landings"
    assert [(o["offer_id"], o["share"]) for o in offers["offers"]] == [(101, 100)]


def test_prefix_is_not_duplicated_and_custom_ids_are_used(client, keitaro):
    data = create(client, name="test_kuliyev_x", domain_id=5, group_id=6, traffic_source_id=7).json()
    assert data["name"] == "test_kuliyev_x"
    campaign = keitaro.campaigns[data["id"]]
    assert (campaign["domain_id"], campaign["group_id"], campaign["traffic_source_id"]) == (5, 6, 7)


def test_bad_geo_is_rejected_before_any_api_call(client, keitaro):
    response = create(client, geo="MX, Mexico")
    assert response.status_code == 400
    assert "Mexico" in response.json()["detail"]
    assert keitaro.calls == []


def test_unknown_offer_creates_nothing(client, keitaro):
    response = create(client, offer_id=999)
    assert response.status_code == 404
    assert keitaro.campaigns == {}


def test_failed_stream_rolls_back_campaign(client, keitaro):
    keitaro.fail_stream_type = "default"
    response = create(client)
    assert response.status_code == 502
    assert keitaro.campaigns == {}
    assert keitaro.streams == {}
    assert len(keitaro.calls_named("delete_campaign")) == 1


def test_campaign_list_marks_campaigns_created_here(client, keitaro):
    created = create(client).json()
    asyncio.run(keitaro.create_campaign({"name": "foreign"}))
    listed = {c["name"]: c for c in client.get("/api/campaigns").json()}
    assert listed["test_kuliyev_campaign1"]["created_here"] is True
    assert listed["foreign"]["created_here"] is False
    assert listed["test_kuliyev_campaign1"]["id"] == created["id"]


# ---------- редактор ----------


def test_view_shows_streams_with_offer_names(client):
    campaign_id = create(client).json()["id"]
    view = client.get(f"/api/campaigns/{campaign_id}").json()
    geo, offers = view["streams"]
    assert not geo["editable"] and geo["offers"] == []
    assert offers["editable"]
    assert offers["offers"] == [
        {"offer_id": 101, "name": "Offer 101", "share": 100, "state": "active", "pinned": False, "removed": False}
    ]


def test_add_offers_and_push(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())

    draft = rows(stream) + [
        {"offer_id": 102, "share": 0, "pinned": False, "removed": False},
        {"offer_id": 103, "share": 0, "pinned": False, "removed": False},
    ]
    preview = client.post("/api/shares/rebalance", json={"offers": draft}).json()
    assert [o["share"] for o in preview["offers"]] == [33, 33, 34]
    assert preview["total"] == 100 and preview["error"] is None

    response = push(client, campaign_id, stream, preview["offers"])
    assert response.status_code == 200, response.text
    sent = keitaro.calls_named("update_stream")[-1][2]
    assert sent == {
        "offers": [
            {"offer_id": 101, "share": 33, "state": "active"},
            {"offer_id": 102, "share": 33, "state": "active"},
            {"offer_id": 103, "share": 34, "state": "active"},
        ]
    }
    assert [(o["offer_id"], o["share"]) for o in response.json()["offers"]] == [(101, 33), (102, 33), (103, 34)]


def test_removed_offer_disappears_from_keitaro_but_can_be_brought_back(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    draft = rows(stream) + [{"offer_id": 102, "share": 0, "pinned": False, "removed": False}]
    stream = push(client, campaign_id, stream, draft).json()
    assert [(o["offer_id"], o["share"]) for o in stream["offers"]] == [(101, 50), (102, 50)]

    draft = rows(stream)
    draft[0]["removed"] = True
    stream = push(client, campaign_id, stream, draft).json()

    in_keitaro = keitaro.streams[stream["id"]]["offers"]
    assert [(o["offer_id"], o["share"]) for o in in_keitaro] == [(102, 100)]
    # Обёртка помнит удалённый оффер и показывает его с нулевой долей
    assert [(o["offer_id"], o["share"], o["removed"]) for o in stream["offers"]] == [(102, 100, False), (101, 0, True)]
    assert stream["offers"][1]["state"] is None

    draft = rows(stream)
    draft[1]["removed"] = False
    stream = push(client, campaign_id, stream, draft).json()
    assert [(o["offer_id"], o["share"], o["removed"]) for o in stream["offers"]] == [(102, 50, False), (101, 50, False)]


def test_pin_is_saved_locally_and_respected(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    draft = rows(stream) + [
        {"offer_id": 102, "share": 0, "pinned": False, "removed": False},
        {"offer_id": 103, "share": 0, "pinned": False, "removed": False},
        {"offer_id": 104, "share": 0, "pinned": False, "removed": False},
    ]
    stream = push(client, campaign_id, stream, draft).json()

    response = client.put(
        f"/api/campaigns/{campaign_id}/streams/{stream['id']}/offers/101/pin", json={"pinned": True, "share": 25}
    )
    assert response.status_code == 204
    updates_before = len(keitaro.calls_named("update_stream"))

    view = client.get(f"/api/campaigns/{campaign_id}").json()
    stream = offer_stream(view)
    assert stream["offers"][0]["pinned"] is True
    assert len(keitaro.calls_named("update_stream")) == updates_before  # закрепление в Keitaro не ходит

    draft = rows(stream)
    draft[1]["removed"] = True  # 102 удаляем, 25% у 101 закреплены
    stream = push(client, campaign_id, stream, draft).json()
    assert [(o["offer_id"], o["share"]) for o in stream["offers"] if not o["removed"]] == [(101, 25), (103, 37), (104, 38)]


def test_manual_share_is_pinned_by_client_and_pushed(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    draft = rows(stream) + [{"offer_id": 102, "share": 0, "pinned": False, "removed": False}]
    draft[0].update(share=70, pinned=True)
    stream = push(client, campaign_id, stream, draft).json()
    assert [(o["offer_id"], o["share"], o["pinned"]) for o in stream["offers"]] == [(101, 70, True), (102, 30, False)]


def test_push_refuses_when_keitaro_changed_meanwhile(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    # Кто-то поменял поток прямо в Keitaro
    asyncio.run(keitaro.update_stream(stream["id"], {"offers": [{"offer_id": 105, "share": 100}]}))
    updates = len(keitaro.calls_named("update_stream"))

    response = push(client, campaign_id, stream, rows(stream))
    assert response.status_code == 409
    assert len(keitaro.calls_named("update_stream")) == updates


def test_push_rejects_empty_stream_and_unknown_offer(client):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())

    draft = rows(stream)
    draft[0]["removed"] = True
    response = push(client, campaign_id, stream, draft)
    assert response.status_code == 400
    assert "хотя бы один" in response.json()["detail"]

    draft = rows(stream) + [{"offer_id": 777, "share": 0, "pinned": False, "removed": False}]
    assert push(client, campaign_id, stream, draft).status_code == 404


def test_push_to_stream_of_other_campaign_is_404(client):
    first = create(client).json()
    second = create(client, name="campaign2").json()
    stream = offer_stream(client.get(f"/api/campaigns/{first['id']}").json())
    response = push(client, second["id"], stream, rows(stream))
    assert response.status_code == 404


def test_rebalance_rejects_pinned_over_100(client):
    response = client.post(
        "/api/shares/rebalance",
        json={"offers": [{"offer_id": 1, "share": 80, "pinned": True}, {"offer_id": 2, "share": 30, "pinned": True}]},
    )
    assert response.status_code == 400


def test_history_records_creation_and_edits(client):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    push(client, campaign_id, stream, rows(stream) + [{"offer_id": 102, "share": 0, "pinned": False, "removed": False}])

    history = client.get(f"/api/campaigns/{campaign_id}/history").json()
    assert [h["action"] for h in history] == ["update_offers", "create_campaign"]
    assert history[0]["details"]["added"] == [102]
    assert history[0]["details"]["after"] == {"101": 50, "102": 50}


def test_push_does_not_reread_stream_after_put(client, keitaro):
    campaign_id = create(client).json()["id"]
    stream = offer_stream(client.get(f"/api/campaigns/{campaign_id}").json())
    keitaro.calls.clear()
    push(client, campaign_id, stream, rows(stream) + [{"offer_id": 102, "share": 0, "pinned": False, "removed": False}])
    assert [c[0] for c in keitaro.calls if c[0] in ("get_stream", "update_stream")] == ["get_stream", "update_stream"]


def test_dictionaries_are_cached(client, keitaro):
    first = client.get("/api/dictionaries").json()
    second = client.get("/api/dictionaries").json()
    assert first == second == {
        "domains": [{"id": 1813, "name": "in.example.xyz"}],
        "groups": [{"id": 10332, "name": "FORTESTS"}],
        "traffic_sources": [{"id": 836, "name": "FORTESTS"}],
    }
    assert len(keitaro.calls_named("list_domains")) == 1


def test_offer_search(client):
    found = client.get("/api/offers", params={"q": "10"}).json()
    assert [o["id"] for o in found][:2] == [101, 102]
    assert [o["id"] for o in client.get("/api/offers", params={"q": "103"}).json()] == [103]


def test_pages_are_served(client):
    for path in ("/", "/campaigns", "/campaigns/1"):
        response = client.get(path)
        assert response.status_code == 200
        assert "<!doctype html>" in response.text.lower()
        assert response.headers["cache-control"] == "no-cache"
    assert client.get("/static/js/editor.js").headers["cache-control"] == "no-cache"


def test_migrations_go_down_and_up(database_url):
    config = alembic_config(database_url)
    sync_url = database_url.replace("+aiosqlite", "")
    command.downgrade(config, "base")
    assert set(inspect(create_engine(sync_url)).get_table_names()) <= {"alembic_version"}
    command.upgrade(config, "head")
    assert {"campaigns", "stream_offers", "operations"} <= set(inspect(create_engine(sync_url)).get_table_names())
