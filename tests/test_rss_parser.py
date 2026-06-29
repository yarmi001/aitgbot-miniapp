"""Tests for RSS parser: mocked HTTP responses, dedup, AI integration, topic normalization."""
import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy import select
from app.models import Article, Topic
from app.core import config as cfg
from app.core import llm as llm_mod
from app.parsers import rss_parser as rp
from app.parsers.rss_parser import RSSParser


RSS_BODY = """<?xml version="1.0"?>
<rss><channel>
  <item><title>AI hit</title><link>https://example.com/a1</link>
    <description>about AI</description>
    <pubDate>Tue, 29 Jun 2026 12:00:00 +0000</pubDate>
  </item>
  <item><title>Sports hit</title><link>https://example.com/s1</link>
    <description>about sports</description>
    <pubDate>Tue, 29 Jun 2026 11:00:00 +0000</pubDate>
  </item>
  <item><title>No link</title></item>
</channel></rss>"""


async def _fake_fetch_ok(http, url):
    return RSS_BODY


@pytest.fixture
def parser_with_feed():
    return RSSParser(["https://example.com/feed.xml"])


@pytest.fixture
def enable_ai():
    """
    Temporarily set the OpenRouter key so the parser actually calls summarize_article.
    The default in conftest is empty (AI disabled) so most parser tests run fast.
    Tests that need AI events set the key via this fixture.
    """
    prev = cfg.settings.openrouter_api_key
    cfg.settings.openrouter_api_key = "TEST_KEY"
    yield
    cfg.settings.openrouter_api_key = prev


@pytest.mark.asyncio
async def test_fetch_and_parse_no_ai(parser_with_feed, db_session):
    """Without OpenRouter key, raw_text[:500] is used; topic remains None."""
    with patch.object(rp, "_do_fetch", new=_fake_fetch_ok):
        count = await parser_with_feed.fetch_and_parse(db_session)
    assert count == 2
    arts = (await db_session.execute(select(Article))).scalars().all()
    assert {a.url for a in arts} == {"https://example.com/a1", "https://example.com/s1"}
    assert all(a.topic_id is None for a in arts)
    assert all(a.published_at is not None for a in arts)


@pytest.mark.asyncio
async def test_fetch_and_parse_with_ai(parser_with_feed, db_session, enable_ai):
    """With OpenRouter, summary and topic come from LLM, topic_id matched in DB."""
    db_session.add(Topic(name="Технологии"))
    await db_session.commit()

    async def fake_summarize(title, raw_text, valid_topics=""):
        if "AI" in title:
            return "Краткий обзор про AI.", "Технологии"
        return "Про спорт.", "Наука"

    # Parser does `from app.core.llm import summarize_article` — patch that name.
    with patch.object(rp, "_do_fetch", new=_fake_fetch_ok), \
         patch.object(rp, "summarize_article", new=fake_summarize):
        count = await parser_with_feed.fetch_and_parse(db_session)

    assert count == 2
    arts = (await db_session.execute(
        select(Article).order_by(Article.url)
    )).scalars().all()
    tech_article = next(a for a in arts if "AI" in a.title)
    sports_article = next(a for a in arts if "Sports" in a.title)
    assert tech_article.summary == "Краткий обзор про AI."
    assert tech_article.topic_id is not None
    assert sports_article.topic_id is None


@pytest.mark.asyncio
async def test_dedup_on_second_run(parser_with_feed, db_session):
    with patch.object(rp, "_do_fetch", new=_fake_fetch_ok):
        n1 = await parser_with_feed.fetch_and_parse(db_session)
        n2 = await parser_with_feed.fetch_and_parse(db_session)
    assert n1 == 2
    assert n2 == 0
    arts_count = (await db_session.execute(select(Article))).scalars().all()
    assert len(arts_count) == 2


@pytest.mark.asyncio
async def test_failed_feed_does_not_kill_subsequent_feeds(db_session):
    parser = RSSParser(["https://bad.example/", "https://good.example/"])

    async def fake_fetch(http, url):
        if "bad" in url:
            raise RuntimeError("net err")
        return RSS_BODY

    with patch.object(rp, "_do_fetch", new=fake_fetch):
        n = await parser.fetch_and_parse(db_session)
    assert n == 2


@pytest.mark.asyncio
async def test_topic_match_is_case_insensitive(db_session, enable_ai):
    db_session.add(Topic(name="Технологии"))
    await db_session.commit()

    async def fake_summarize(title, raw_text, valid_topics=""):
        return "...", "ТЕХНОЛОГИИ"

    with patch.object(rp, "_do_fetch", new=_fake_fetch_ok), \
         patch.object(rp, "summarize_article", new=fake_summarize):
        await RSSParser(["u"]).fetch_and_parse(db_session)

    arts = (await db_session.execute(select(Article))).scalars().all()
    tech = next(a for a in arts if "AI" in a.title)
    assert tech.topic_id is not None


@pytest.mark.asyncio
async def test_summarize_skipped_when_no_text(parser_with_feed, db_session):
    body = """<?xml version="1.0"?>
    <rss><channel>
      <item><title>Empty</title><link>https://example.com/empty</link></item>
    </channel></rss>"""
    async def fake_fetch_empty(http, url):
        return body
    with patch.object(rp, "_do_fetch", new=fake_fetch_empty):
        n = await parser_with_feed.fetch_and_parse(db_session)
    assert n == 1
    arts = (await db_session.execute(select(Article))).scalars().all()
    assert arts[0].summary == ""
    assert arts[0].topic_id is None
