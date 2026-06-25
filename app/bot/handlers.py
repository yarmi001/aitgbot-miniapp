from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.services.user_service import UserService
from app.services.digest_service import send_digest_to_user, get_digest_articles, format_digest_message
from app.models import Article, User
from app.bot.states import SettingsForm
from app.bot.instance import get_bot
import re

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
        "/mysubs — мои подписки\n"
        "/digest — получить дайджест прямо сейчас\n"
        "/latest — последние 5 новостей\n"
        "/search <запрос> — поиск статей\n"
        "/settings — настройки рассылки"
    )


@router.message(Command("topics"))
async def cmd_topics(message: Message, session: AsyncSession):
    user_service = UserService(session)
    topics = await user_service.get_all_topics()
    if not topics:
        await message.answer("Тем пока нет.")
        return
    lines = ["<b>Доступные темы:</b>"]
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
        await message.answer("Использование: /unsubscribe <id темы>")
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


@router.message(Command("digest"))
async def cmd_digest(message: Message, session: AsyncSession):
    user_service = UserService(session)
    user = await user_service.get_or_create_user(message.from_user.id)
    bot = get_bot()
    if not bot:
        await message.answer("Бот недоступен.")
        return
    await message.answer("Генерирую дайджест...")
    sent = await send_digest_to_user(bot, user, session)
    if not sent:
        await message.answer("Не удалось отправить дайджест. Проверь подписки (/mysubs).")


@router.message(Command("latest"))
async def cmd_latest(message: Message, session: AsyncSession):
    result = await session.execute(
        select(Article).order_by(Article.published_at.desc()).limit(5)
    )
    articles = result.scalars().all()
    if not articles:
        await message.answer("Статей пока нет. Дождись следующего запуска парсера.")
        return
    lines = ["<b>Последние 5 статей:</b>\n"]
    for i, a in enumerate(articles, 1):
        topic_name = a.topic.name if a.topic else "Без темы"
        lines.append(
            f"{i}. <b>{a.title}</b>\n"
            f"   <i>{topic_name}</i>\n"
            f"   <a href=\"{a.url}\">Читать</a>\n"
        )
    await message.answer("\n".join(lines), parse_mode="HTML", disable_web_page_preview=True)


@router.message(Command("search"))
async def cmd_search(message: Message, session: AsyncSession):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Использование: /search <запрос>")
        return
    query = parts[1].strip()
    result = await session.execute(
        select(Article)
        .where(Article.title.ilike(f"%{query}%") | Article.summary.ilike(f"%{query}%"))
        .order_by(Article.published_at.desc())
        .limit(5)
    )
    articles = result.scalars().all()
    if not articles:
        await message.answer(f"Ничего не найдено по запросу «{query}».")
        return
    lines = [f"<b>Результаты поиска «{query}»:</b>\n"]
    for i, a in enumerate(articles, 1):
        topic_name = a.topic.name if a.topic else "Без темы"
        lines.append(
            f"{i}. <b>{a.title}</b>\n"
            f"   <i>{topic_name}</i>\n"
            f"   <a href=\"{a.url}\">Читать</a>\n"
        )
    await message.answer("\n".join(lines), parse_mode="HTML", disable_web_page_preview=True)


# --- /settings FSM ---

@router.message(Command("settings"))
async def cmd_settings(message: Message, state: FSMContext, session: AsyncSession):
    user_service = UserService(session)
    user = await user_service.get_or_create_user(message.from_user.id)
    await message.answer(
        f"<b>Текущие настройки:</b>\n"
        f"  Время дайджеста: <b>{user.digest_time or '09:00'}</b> (UTC)\n"
        f"  Количество статей: <b>{user.digest_count}</b>\n\n"
        "Введи новое время в формате <b>HH:MM</b> (UTC), например: 08:30\n"
        "Или /cancel для отмены.",
        parse_mode="HTML"
    )
    await state.set_state(SettingsForm.waiting_for_time)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current = await state.get_state()
    if current:
        await state.clear()
        await message.answer("Настройка отменена.")
    else:
        await message.answer("Нечего отменять.")


@router.message(SettingsForm.waiting_for_time)
async def process_settings_time(message: Message, state: FSMContext):
    time_str = message.text.strip()
    if not re.match(r"^\d{2}:\d{2}$", time_str):
        await message.answer("Неверный формат. Введи время как HH:MM, например: 09:00")
        return
    h, m = int(time_str[:2]), int(time_str[3:])
    if h > 23 or m > 59:
        await message.answer("Недопустимое время. Часы 0-23, минуты 0-59.")
        return
    await state.update_data(digest_time=time_str)
    await message.answer(
        f"Время установлено: <b>{time_str}</b> UTC.\n"
        "Теперь введи количество статей в дайджесте (1–20):",
        parse_mode="HTML"
    )
    await state.set_state(SettingsForm.waiting_for_count)


@router.message(SettingsForm.waiting_for_count)
async def process_settings_count(message: Message, state: FSMContext, session: AsyncSession):
    text = message.text.strip()
    if not text.isdigit() or not (1 <= int(text) <= 20):
        await message.answer("Введи число от 1 до 20.")
        return
    data = await state.get_data()
    digest_time = data["digest_time"]
    digest_count = int(text)

    user_service = UserService(session)
    user = await user_service.get_or_create_user(message.from_user.id)
    user.digest_time = digest_time
    user.digest_count = digest_count
    await session.commit()
    await state.clear()

    await message.answer(
        f"Настройки сохранены:\n"
        f"  Время: <b>{digest_time}</b> UTC\n"
        f"  Статей: <b>{digest_count}</b>",
        parse_mode="HTML"
    )
