from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.models import User, Topic, UserSubscription


class UserService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_or_create_user(self, tg_id: int) -> User:
        result = await self.session.execute(select(User).where(User.tg_id == tg_id))
        user = result.scalar_one_or_none()
        if not user:
            user = User(tg_id=tg_id)
            self.session.add(user)
            await self.session.commit()
            await self.session.refresh(user)
        return user

    async def get_all_topics(self) -> list[Topic]:
        result = await self.session.execute(select(Topic).order_by(Topic.id))
        return list(result.scalars().all())

    async def subscribe(self, tg_id: int, topic_id: int) -> bool:
        """Subscribe user to topic. Returns False if already subscribed."""
        user = await self.get_or_create_user(tg_id)
        existing = await self.session.execute(
            select(UserSubscription).where(
                UserSubscription.user_id == user.id,
                UserSubscription.topic_id == topic_id,
            )
        )
        if existing.scalar_one_or_none():
            return False
        # Verify topic exists
        topic = await self.session.get(Topic, topic_id)
        if not topic:
            return False
        sub = UserSubscription(user_id=user.id, topic_id=topic_id)
        self.session.add(sub)
        await self.session.commit()
        return True

    async def unsubscribe(self, tg_id: int, topic_id: int) -> bool:
        """Unsubscribe user from topic. Returns False if not subscribed."""
        user = await self.get_or_create_user(tg_id)
        result = await self.session.execute(
            select(UserSubscription).where(
                UserSubscription.user_id == user.id,
                UserSubscription.topic_id == topic_id,
            )
        )
        sub = result.scalar_one_or_none()
        if not sub:
            return False
        await self.session.delete(sub)
        await self.session.commit()
        return True

    async def get_user_subscriptions(self, tg_id: int) -> list[Topic]:
        user = await self.get_or_create_user(tg_id)
        result = await self.session.execute(
            select(Topic)
            .join(UserSubscription, UserSubscription.topic_id == Topic.id)
            .where(UserSubscription.user_id == user.id)
            .order_by(Topic.name)
        )
        return list(result.scalars().all())
