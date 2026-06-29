"""Shared pytest fixtures: ephemeral SQLite DB, app instance, valid initData helper."""
from __future__ import annotations

import os
import pytest
import pytest_asyncio
from datetime import datetime, timezone
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Force test-friendly config BEFORE importing app modules.
# Using SQLite for tests — no Postgres needed in CI/local.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "TEST_BOT_TOKEN")
os.environ["OPENROUTER_API_KEY"] = ""  # AI off in tests
os.environ["DEBUG"] = "true"
os.environ["OPENROUTER_MODEL"] = "test-model"

# Now it is safe to import the app
from app.core import config as cfg  # noqa: E402
cfg.settings.openrouter_api_key = ""
cfg.settings.telegram_bot_token = "TEST_BOT_TOKEN"
cfg.settings.debug = True

from app.core import database as db_mod  # noqa: E402
from app.core.database import Base  # noqa: E402
import app.models  # noqa: E402,F401  — register tables on Base.metadata
from app.main import app  # noqa: E402
from app.core.telegram_auth import sign_init_data, TelegramUser  # noqa: E402


# Module-scoped engine so all tests share one connection pool over an in-memory DB.
_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
)
TestSessionLocal = async_sessionmaker(_test_engine, expire_on_commit=False, class_=AsyncSession)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _create_schema():
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture
async def db_engine():
    """Truncate all tables before each test so each test starts clean."""
    from sqlalchemy import text
    async with _test_engine.begin() as conn:
        for tbl in reversed(Base.metadata.sorted_tables):
            await conn.execute(text(f'DELETE FROM "{tbl.name}"'))
    return _test_engine


@pytest_asyncio.fixture
async def db_session(db_engine):
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def seeded(db_engine):
    """Topic seed + a single User with a subscription and two articles."""
    from app.models import Topic, Article, User, UserSubscription
    async with TestSessionLocal() as s:
        t_tech = Topic(name="Технологии")
        t_sci = Topic(name="Наука")
        s.add_all([t_tech, t_sci])
        await s.flush()
        u = User(tg_id=42, digest_count=3)  # digest_time starts None (opt-in)
        s.add(u)
        await s.flush()
        s.add(UserSubscription(user_id=u.id, topic_id=t_tech.id))
        a1 = Article(
            url="https://example.com/ai",
            title="AI news",
            summary="Some AI news.",
            topic_id=t_tech.id,
            published_at=datetime(2026, 6, 29, 12, tzinfo=timezone.utc),
        )
        a2 = Article(
            url="https://example.com/space",
            title="Space news",
            summary="Some space news.",
            topic_id=t_sci.id,
            published_at=datetime(2026, 6, 28, 12, tzinfo=timezone.utc),
        )
        s.add_all([a1, a2])
        await s.commit()
    return {
        "user_tg_id": 42,
        "topic_tech_id": t_tech.id,
        "topic_sci_id": t_sci.id,
        "article_a1_id": a1.id,
        "article_a2_id": a2.id,
    }


# Patch global db_mod so any module (e.g. digest_service) using `async_session`
# instance reaches our SQLite test DB.
@pytest.fixture(autouse=True)
def _patch_global_db_to_sqlite():
    old_engine, old_session = db_mod.engine, db_mod.async_session
    db_mod.engine = _test_engine
    db_mod.async_session = TestSessionLocal
    yield
    db_mod.engine, db_mod.async_session = old_engine, old_session


def make_init_data(tg_id: int = 42, bot_token: str | None = None) -> str:
    return sign_init_data(
        TelegramUser(id=tg_id, first_name="Tester"),
        bot_token or "TEST_BOT_TOKEN",
    )


def auth_headers(tg_id: int = 42) -> dict[str, str]:
    # real auth path — initData + signed HMAC
    return {
        "Authorization": f"tma {make_init_data(tg_id)}",
    }


@pytest_asyncio.fixture
async def client(db_engine, seeded):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
