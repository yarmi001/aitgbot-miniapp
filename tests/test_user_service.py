"""Tests for UserService."""
import pytest
from app.models import User, UserSubscription, Topic
from app.services.user_service import UserService


@pytest.mark.asyncio
async def test_get_or_create_creates_once(db_session):
    svc = UserService(db_session)
    u1 = await svc.get_or_create_user(tg_id=99)
    u2 = await svc.get_or_create_user(tg_id=99)
    assert u1.id == u2.id, "must return same user"


@pytest.mark.asyncio
async def test_subscribe_returns_false_for_unknown_topic(db_session):
    svc = UserService(db_session)
    ok = await svc.subscribe(tg_id=100, topic_id=999_999)
    assert ok is False, "missing topic must not subscribe"


@pytest.mark.asyncio
async def test_subscribe_and_unsubscribe_are_inverse(db_session):
    tech = Topic(name="Tech")
    sci = Topic(name="Science")
    db_session.add_all([tech, sci])
    await db_session.commit()

    svc = UserService(db_session)
    assert await svc.subscribe(tg_id=1, topic_id=tech.id) is True
    assert await svc.subscribe(tg_id=1, topic_id=sci.id) is True
    assert len(await svc.get_user_subscriptions(tg_id=1)) == 2

    assert await svc.unsubscribe(tg_id=1, topic_id=tech.id) is True
    assert await svc.unsubscribe(tg_id=1, topic_id=tech.id) is False, "double unsubscribe returns False"

    remaining = await svc.get_user_subscriptions(tg_id=1)
    assert len(remaining) == 1
    assert remaining[0].id == sci.id


@pytest.mark.asyncio
async def test_get_all_topics_sorted_by_name(db_session):
    db_session.add_all([Topic(name="Zebra"), Topic(name="Alpha"), Topic(name="Beta")])
    await db_session.commit()
    topics = await UserService(db_session).get_all_topics()
    assert [t.name for t in topics] == ["Alpha", "Beta", "Zebra"]
