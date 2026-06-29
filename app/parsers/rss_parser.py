import logging
import asyncio
from datetime import datetime, timezone
from typing import List, Optional
import aiohttp
import feedparser
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Article, Topic
from app.core.config import settings
from app.core.llm import summarize_article

logger = logging.getLogger(__name__)


async def _do_fetch(http: aiohttp.ClientSession, url: str) -> str:
    """Module-level helper so tests can monkeypatch it cleanly (no `self` binding)."""
    async with http.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
        resp.raise_for_status()
        return await resp.text()


def _parse_published_at(entry) -> datetime:
    """Parse entry.published_parsed to UTC datetime, fallback to now()."""
    try:
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    except Exception:
        pass
    return datetime.now(timezone.utc)


class RSSParser:
    def __init__(self, sources: List[str]):
        self.sources = sources

    @staticmethod
    async def _load_topic_map(session: AsyncSession) -> dict[str, int]:
        """Load all topics once into a name -> id dict for fast lookup."""
        result = await session.execute(select(Topic.id, Topic.name))
        return {name: id_ for id_, name in result.fetchall()}

    def fetch_and_parse(self, session: AsyncSession) -> int:
        return _run_fetch_and_parse(self, session)


async def _run_fetch_and_parse(parser: "RSSParser", session: AsyncSession) -> int:
    """The body of the fetch-and-save loop. Extracted so tests can patch
    `app.parsers.rss_parser._do_fetch` at the module level without involving
    descriptor-bound self."""
    total_new = 0
    use_ai = bool(settings.openrouter_api_key)

    topic_map = await RSSParser._load_topic_map(session)
    valid_topics_text = ", ".join(topic_map.keys()) if topic_map else ""
    if use_ai and not valid_topics_text:
        # No topics in the DB → AI summarisation still runs but topic pickup may fail
        pass

    async with aiohttp.ClientSession() as http:
        for url in parser.sources:
            try:
                raw_content = await _do_fetch(http, url)
                feed = feedparser.parse(raw_content)

                entries_by_url = {
                    e["link"]: e for e in feed.entries if e.get("link")
                }
                if not entries_by_url:
                    continue

                # Batch dedup of all URLs in this feed
                existing_q = await session.execute(
                    select(Article.url).where(Article.url.in_(entries_by_url.keys()))
                )
                existing_urls = {row[0] for row in existing_q.fetchall()}
                new_urls = [u for u in entries_by_url if u not in existing_urls]
                feed_new = 0

                for article_url in new_urls:
                    entry = entries_by_url[article_url]
                    title = entry.get("title", "No title")
                    raw_text = entry.get("summary", entry.get("description", "")) or ""
                    published_at = _parse_published_at(entry)

                    if use_ai and raw_text:
                        summary, topic_label = await summarize_article(
                            title, raw_text, valid_topics=valid_topics_text
                        )
                    else:
                        summary = raw_text[:500]
                        topic_label = None

                    # Normalize topic case-insensitively against known topics
                    topic_id = None
                    if topic_label and topic_map:
                        norm = topic_label.strip().lower()
                        for tname, tid in topic_map.items():
                            if tname.lower() == norm:
                                topic_id = tid
                                break

                    article = Article(
                        url=article_url,
                        title=title,
                        summary=summary,
                        topic_id=topic_id,
                        published_at=published_at,
                    )
                    session.add(article)
                    feed_new += 1

                await session.commit()
                total_new += feed_new
                logger.info(
                    f"Feed {url}: {feed_new} new articles (AI={'on' if use_ai else 'off'})"
                )

            except aiohttp.ClientResponseError as e:
                logger.error(f"Feed {url} returned HTTP {e.status}: {e.message}")
                await session.rollback()
            except Exception as e:
                logger.error(f"Error processing feed {url}: {e}")
                await session.rollback()

    return total_new
