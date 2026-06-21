from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.user_service import UserService

router = Router()


@router.message(Command("start"))
async def cmd_start(message: Message, session: AsyncSession):
    user_service = UserService(session)
    await user_service.get_or_create_user(message.from_user.id)
    await message.answer("Welcome! Use /topics to see available topics.")


@router.message(Command("topics"))
async def cmd_topics(message: Message, session: AsyncSession):
    # TODO: implement topics list
    await message.answer("Topics: (placeholder)")


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, session: AsyncSession):
    # TODO: implement subscribe
    await message.answer("Subscribed (placeholder)")


@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message, session: AsyncSession):
    # TODO: implement
    await message.answer("Unsubscribed (placeholder)")


@router.message(Command("mysubs"))
async def cmd_mysubs(message: Message, session: AsyncSession):
    # TODO: list subs
    await message.answer("Your subscriptions: (placeholder)")
