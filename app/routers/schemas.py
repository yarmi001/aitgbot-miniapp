from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class TopicOut(BaseModel):
    id: int
    name: str

    model_config = {"from_attributes": True}


class ArticleOut(BaseModel):
    id: int
    url: str
    title: str
    summary: Optional[str] = None
    topic_id: Optional[int] = None
    topic: Optional[TopicOut] = None
    published_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SubscriptionIn(BaseModel):
    topic_id: int


class UserSettingsOut(BaseModel):
    digest_time: Optional[str] = "09:00"
    digest_count: int = 5

    model_config = {"from_attributes": True}


class UserSettingsIn(BaseModel):
    digest_time: Optional[str] = None
    digest_count: Optional[int] = None


class StatsOut(BaseModel):
    total_read: int
    top_topics: list[TopicOut] = []
    """True once read_history starts being filled from Mini App (stage 3)."""
    stage3_ready: bool = False
