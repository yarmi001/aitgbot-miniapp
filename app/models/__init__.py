from sqlalchemy import Column, Integer, BigInteger, String, Text, ForeignKey, DateTime, JSON, Time
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func
from typing import Optional
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, default={})

    # Digest settings (opt-in — digest_time is NULL until /settings is set)
    digest_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, default=None)  # "HH:MM" or None
    digest_count: Mapped[int] = mapped_column(Integer, default=5)
    last_digest_at: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)

    subscriptions = relationship("UserSubscription", back_populates="user")
    read_history = relationship("ReadHistory", back_populates="user")


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    articles = relationship("Article", back_populates="topic")
    subscriptions = relationship("UserSubscription", back_populates="topic")


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    topic_id: Mapped[Optional[int]] = mapped_column(ForeignKey("topics.id"), nullable=True)
    published_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    topic = relationship("Topic", back_populates="articles")
    read_history = relationship("ReadHistory", back_populates="article")


class UserSubscription(Base):
    __tablename__ = "user_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id"), nullable=False)

    user = relationship("User", back_populates="subscriptions")
    topic = relationship("Topic", back_populates="subscriptions")


class ReadHistory(Base):
    __tablename__ = "read_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), nullable=False)
    read_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="read_history")
    article = relationship("Article", back_populates="read_history")
