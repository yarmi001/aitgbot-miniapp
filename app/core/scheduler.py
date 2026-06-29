import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from app.core.config import settings
from app.core.database import async_session
from app.parsers.rss_parser import RSSParser

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _run_parser():
    parser = RSSParser(settings.rss_sources)
    async with async_session() as session:
        count = await parser.fetch_and_parse(session)
        logger.info(f"Scheduled parser run: {count} new articles")


async def _run_digest_check():
    from app.services.digest_service import check_and_send_digests
    from app.bot.instance import get_bot
    bot = get_bot()
    if not bot:
        return
    await check_and_send_digests(bot)


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")

    # Catch errors inside the job instead of letting the scheduler thread die.
    scheduler.add_job(
        _run_parser,
        trigger=IntervalTrigger(seconds=settings.parse_interval),
        id="rss_parser",
        replace_existing=True,
        misfire_grace_time=60,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        _run_digest_check,
        trigger=CronTrigger(minute="*"),
        id="digest_check",
        replace_existing=True,
        misfire_grace_time=30,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_listener(_on_job_error, apscheduler.events.EVENT_JOB_ERROR)
    return scheduler


def _on_job_error(event):
    """Decorator-style: APScheduler swallows the exception but reports here."""
    logger.exception(f"Scheduled job {event.job_id} raised: {event.exception}")


def get_scheduler() -> AsyncIOScheduler | None:
    return _scheduler


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    _scheduler = create_scheduler()
    _scheduler.start()
    logger.info("APScheduler started")
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("APScheduler stopped")
