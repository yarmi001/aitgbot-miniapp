"""Tests for digest_service (no bot running — only the pure-logic helper)."""
import pytest
from datetime import datetime, timezone
from app.models import Topic, Article, User, UserSubscription
from app.services.digest_service import (
    format_digest_message,
    get_digest_articles,
    send_digest_to_user,
    DIGEST_MAX_COUNT,
)
from unittest.mock import AsyncMock


@pytest.mark.asyncio
async def test_format_empty_says_no_news():
    txt = format_digest_message([])
    assert "Нет новых статей" in txt


@pytest.mark.asyncio
async def test_get_digest_no_subs_returns_empty(db_engine):
    from app.core import database as db_mod
    Session = db_mod.async_session
    async with Session() as s:
        u = User(tg_id=555)
        s.add(u)
        await s.commit()
        arts = await get_digest_articles(s, u, limit=DIGEST_MAX_COUNT)
    assert arts == []


@pytest.mark.asyncio
async def test_get_digest_respects_last_digest_at(db_engine):
    from app.core import database as db_mod
    Session = db_mod.async_session
    cutoff = datetime(2026, 6, 28, 12, tzinfo=timezone.utc)
    old_pub = datetime(2026, 6, 27, 12, tzinfo=timezone.utc)
    new_pub = datetime(2026, 6, 29, 12, tzinfo=timezone.utc)

    async with Session() as s:
        topic = Topic(name="Tech")
        s.add(topic)
        await s.flush()
        u = User(tg_id=1, last_digest_at=cutoff, digest_count=10)
        s.add(u)
        await s.flush()
        s.add(UserSubscription(user_id=u.id, topic_id=topic.id))
        s.add(Article(url="o", title="old", topic_id=topic.id, published_at=old_pub))
        s.add(Article(url="n", title="new", topic_id=topic.id, published_at=new_pub))
        await s.commit()
        arts = await get_digest_articles(s, u, limit=10)

    titles = [a.title for a in arts]
    assert "new" in titles
    assert "old" not in titles, "only articles newer than last_digest_at should be included"


@pytest.mark.asyncio
async def test_send_digest_to_user_skips_when_no_articles(db_engine):
    """Empty digests must NOT be sent AND must NOT advance last_digest_at."""
    from app.core import database as db_mod
    Session = db_mod.async_session
    fake_bot = AsyncMock()

    async with Session() as s:
        u = User(tg_id=2, digest_time="10:00", digest_count=5, last_digest_at=None)
        s.add(u)
        await s.commit()

        ok = await send_digest_to_user(fake_bot, u, s)
        assert ok is False
        assert fake_bot.send_message.await_count == 0

        await s.refresh(u)
        assert u.last_digest_at is None, "last_digest_at must NOT advance when no articles"


@pytest.mark.asyncio
async def test_send_digest_to_user_sends_and_advances_on_articles(db_engine):
    from app.core import database as db_mod
    Session = db_mod.async_session
    fake_bot = AsyncMock()

    async with Session() as s:
        t = Topic(name="Tech")
        s.add(t)
        await s.flush()
        u = User(tg_id=3, digest_time="10:00", digest_count=5)
        s.add(u)
        await s.flush()
        s.add(UserSubscription(user_id=u.id, topic_id=t.id))
        s.add(Article(
            url="https://x.com/a",
            title="Hello",
            topic_id=t.id,
            published_at=datetime.now(timezone.utc),
        ))
        await s.commit()

        ok = await send_digest_to_user(fake_bot, u, s)
        assert ok is True
        assert fake_bot.send_message.await_count == 1
        sent_text = fake_bot.send_message.await_args.args[1]
        assert "Hello" in sent_text
        await s.refresh(u)
        assert u.last_digest_at is not None, "last_digest_at must advance on successful send"


@pytest.mark.asyncio
async def test_send_digest_rollback_on_send_failure(db_engine):
    """If bot.send_message raises AFTER we mutate state, last_digest_at must be rolled back."""
    from app.core import database as db_mod
    Session = db_mod.async_session
    fake_bot = AsyncMock()
    fake_bot.send_message.side_effect = RuntimeError("blocked by user")

    async with Session() as s:
        t = Topic(name="Tech")
        s.add(t)
        await s.flush()
        u = User(tg_id=4, digest_time="10:00", digest_count=5)
        s.add(u)
        await s.flush()
        s.add(UserSubscription(user_id=u.id, topic_id=t.id))
        s.add(Article(
            url="https://x.com/a",
            title="Hello",
            topic_id=t.id,
            published_at=datetime.now(timezone.utc),
        ))
        await s.commit()

        ok = await send_digest_to_user(fake_bot, u, s)
        assert ok is False
        await s.refresh(u)
        assert u.last_digest_at is None, "rollback on send failure must clear last_digest_at"
