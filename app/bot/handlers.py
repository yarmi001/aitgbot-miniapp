from aiogram import Router
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.user_service import UserService

router = Router()


@router.message(Command("start"))
async def cmd_start(message: Message, session: AsyncSession):
    user_service = UserService(session)
    await user_service.get_or_create_user(message.from_user.id)
    await message.answer(
        "Привет! Я бот для отслеживания новостей.\n\n"
        "/topics — список доступных тем\n"
        "/subscribe <id> — подписаться на тему\n"
        "/unsubscribe <id> — отписаться от темы\n"
        "/mysubs — мои подписки"
    )


@router.message(Command("topics"))
async def cmd_topics(message: Message, session: AsyncSession):
    user_service = UserService(session)
    topics = await user_service.get_all_topics()
    if not topics:
        await message.answer("Тем пока нет. Добавьте их через миграцию seed.")
        return
    lines = [f"<b>Доступные темы:</b>"]
    for t in topics:
        lines.append(f"  {t.id}. {t.name}")
    lines.append("\nИспользуй /subscribe &lt;id&gt; чтобы подписаться.")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, session: AsyncSession):
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /subscribe <id темы>\nПосмотри /topics для списка.")
        return
    topic_id = int(parts[1])
    user_service = UserService(session)
    ok = await user_service.subscribe(message.from_user.id, topic_id)
    if ok:
        await message.answer(f"Подписан на тему #{topic_id}.")
    else:
        await message.answer(f"Уже подписан или тема #{topic_id} не существует.")


@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message, session: AsyncSession):
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /unsubscribe <id темы>\nПосмотри /mysubs для списка.")
        return
    topic_id = int(parts[1])
    user_service = UserService(session)
    ok = await user_service.unsubscribe(message.from_user.id, topic_id)
    if ok:
        await message.answer(f"Отписан от темы #{topic_id}.")
    else:
        await message.answer(f"Ты не был подписан на тему #{topic_id}.")


@router.message(Command("mysubs"))
async def cmd_mysubs(message: Message, session: AsyncSession):
    user_service = UserService(session)
    topics = await user_service.get_user_subscriptions(message.from_user.id)
    if not topics:
        await message.answer("У тебя нет подписок. Используй /topics и /subscribe <id>.")
        return
    lines = ["<b>Твои подписки:</b>"]
    for t in topics:
        lines.append(f"  {t.id}. {t.name}")
    await message.answer("\n".join(lines), parse_mode="HTML")
