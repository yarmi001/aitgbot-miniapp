from aiogram import Bot, Dispatcher
from app.core.config import settings
from app.bot.handlers import router as bot_router


async def start_bot():
    bot = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher()
    dp.include_router(bot_router)
    # For polling (dev):
    # await dp.start_polling(bot)
    # For webhook in prod, use FastAPI integration
    print("Bot started (placeholder)")
