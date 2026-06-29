import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from app.core.config import settings
from app.core.database import async_session
from app.bot.instance import set_bot, get_bot
from app.bot.handlers import router as bot_router

logger = logging.getLogger(__name__)


async def db_middleware(handler, event, data):
    """Inject SQLAlchemy session into every handler. Rolls back on error."""
    async with async_session() as session:
        data["session"] = session
        try:
            return await handler(event, data)
        except Exception as e:
            await session.rollback()
            logger.exception(f"Handler error, session rolled back: {e}")
            raise


def create_bot_and_dp():
    bot = Bot(token=settings.telegram_bot_token)
    set_bot(bot)
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(db_middleware)
    dp.include_router(bot_router)
    return bot, dp


async def start_polling():
    bot, dp = create_bot_and_dp()
    try:
        from app.bot.handlers import setup_bot_menu
        await setup_bot_menu()
    except Exception:
        # menu registration is a nice-to-have; never block polling
        import logging
        logging.getLogger(__name__).exception("setup_bot_menu failed")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
