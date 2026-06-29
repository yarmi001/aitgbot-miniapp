"""End-to-end HTTP tests for /api/* via httpx."""
import pytest
from datetime import datetime, timezone
from conftest import auth_headers
from sqlalchemy import select
from app.models import Article, Topic, User, UserSubscription


@pytest.mark.asyncio
async def test_feed_requires_auth(client):
    resp = await client.get("/api/feed")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_feed_returns_user_subscriptions(client, seeded):
    r = await client.get("/api/feed", headers=auth_headers(seeded["user_tg_id"]))
    assert r.status_code == 200
    data = r.json()
    # User is subscribed only to "Технологии", so 1 article
    assert len(data) == 1
    assert data[0]["topic"]["name"] == "Технологии"


@pytest.mark.asyncio
async def test_feed_offset_and_limit(client, db_engine, seeded):
    """Pagination works."""
    from app.core import database as db_mod
    Session = db_mod.async_session
    async with Session() as s:
        t_tech = (await s.execute(
            select(Topic).where(Topic.name == "Технологии")
        )).scalar_one()
        for i in range(5):
            s.add(Article(
                url=f"https://example.com/x{i}",
                title=f"X{i}",
                topic_id=t_tech.id,
                published_at=datetime(2026, 6, 27, 12, tzinfo=timezone.utc),
            ))
        await s.commit()
    r = await client.get(
        "/api/feed?limit=2&offset=1",
        headers=auth_headers(seeded["user_tg_id"]),
    )
    assert r.status_code == 200
    assert len(r.json()) == 2


@pytest.mark.asyncio
async def test_topics_listed_sorted_by_name(client):
    r = await client.get("/api/topics")
    assert r.status_code == 200
    names = [t["name"] for t in r.json()]
    assert names == sorted(names)


@pytest.mark.asyncio
async def test_subscribe_and_unsubscribe_flow(client, seeded, db_session):
    tg = seeded["user_tg_id"]
    sci = seeded["topic_sci_id"]
    r = await client.post("/api/subscriptions", json={"topic_id": sci},
                          headers=auth_headers(tg))
    assert r.status_code == 201
    # Idempotent
    r2 = await client.post("/api/subscriptions", json={"topic_id": sci},
                           headers=auth_headers(tg))
    assert r2.status_code == 409

    r3 = await client.delete(f"/api/subscriptions/{sci}", headers=auth_headers(tg))
    assert r3.status_code == 200
    r4 = await client.delete(f"/api/subscriptions/{sci}", headers=auth_headers(tg))
    assert r4.status_code == 404


@pytest.mark.asyncio
async def test_settings_get_put_and_validation(client, seeded):
    tg = seeded["user_tg_id"]
    # GET — default None
    r = await client.get("/api/settings", headers=auth_headers(tg))
    assert r.status_code == 200
    assert r.json()["digest_time"] is None

    # PUT invalid format
    r = await client.put("/api/settings", json={"digest_time": "9:00 am"},
                         headers=auth_headers(tg))
    assert r.status_code == 422

    # PUT out-of-range count
    r = await client.put("/api/settings", json={"digest_count": 0},
                         headers=auth_headers(tg))
    assert r.status_code == 422

    # PUT valid
    r = await client.put("/api/settings",
                         json={"digest_time": "07:30", "digest_count": 10},
                         headers=auth_headers(tg))
    assert r.status_code == 200
    assert r.json()["digest_time"] == "07:30"
    assert r.json()["digest_count"] == 10


@pytest.mark.asyncio
async def test_reads_mark_idempotent_and_unblocks_stats(client, seeded):
    tg = seeded["user_tg_id"]
    article_id = seeded["article_a1_id"]
    # /api/stats before any reads
    r = await client.get("/api/stats", headers=auth_headers(tg))
    assert r.json() == {
        "total_read": 0,
        "top_topics": [],
        "stage3_ready": True,
    }
    # Mark a read
    r = await client.post("/api/reads", json={"article_id": article_id},
                          headers=auth_headers(tg))
    assert r.status_code == 201
    r2 = await client.post("/api/reads", json={"article_id": article_id},
                           headers=auth_headers(tg))
    # Idempotent: returns 201 with already=true, no 5xx
    assert r2.status_code == 201
    assert r2.json()["already"] is True
    # Stats now reports the read
    r3 = await client.get("/api/stats", headers=auth_headers(tg))
    body = r3.json()
    assert body["total_read"] == 1
    assert body["top_topics"][0]["name"] == "Технологии"


@pytest.mark.asyncio
async def test_invalid_init_data_rejected(client):
    r = await client.get("/api/feed", headers={"Authorization": "tma garbage"})
    assert r.status_code == 401
    assert "Invalid Telegram initData" in r.text


@pytest.mark.asyncio
async def test_articles_endpoint_returns_sorted(client, seeded):
    r = await client.get("/articles/?limit=10")
    assert r.status_code == 200
    dates = [a["published_at"] for a in r.json() if a["published_at"]]
    assert dates == sorted(dates, reverse=True), "articles must be DESC by published_at"


@pytest.mark.asyncio
async def test_health_pings_db(client):
    r = await client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"


@pytest.mark.asyncio
async def test_404_for_unknown_user_when_debug_off(client, seeded):
    """If DEBUG=false, an unknown user with no initData gets 401, not auto-create."""
    from app.core import config
    from app.core import database as db_mod
    from unittest.mock import AsyncMock
    Session = db_mod.async_session

    original = client.headers
    try:
        # Re-bind the app's debug setting dynamically through env override before request
        import app.routers.api as api_router
        original_debug = api_router.settings.debug
        api_router.settings.debug = False
        # Use no auth headers AT ALL
        from httpx import AsyncClient, ASGITransport
        transport = ASGITransport(app=client._transport.app)
        async with AsyncClient(transport=transport, base_url="http://test") as bare:
            r = await bare.get("/api/topics")
            # /api/topics is public → 200
            assert r.status_code == 200
            r = await bare.get("/api/feed")
            assert r.status_code == 401
    finally:
        api_router.settings.debug = original_debug
