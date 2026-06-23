"""Seed initial topics

Revision ID: 0002_seed_topics
Revises: 0001_init_tables
Create Date: 2026-06-23

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_seed_topics"
down_revision: Union[str, None] = "0001_init_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TOPICS = [
    "Технологии",
    "Наука",
    "Политика",
    "Экономика",
    "Спорт",
    "Культура",
    "Здоровье",
    "Мир",
]


def upgrade() -> None:
    topics_table = sa.table("topics", sa.column("name", sa.String))
    op.bulk_insert(topics_table, [{"name": name} for name in TOPICS])


def downgrade() -> None:
    op.execute("DELETE FROM topics WHERE name = ANY(ARRAY[{}])".format(
        ", ".join(f"'{n}'" for n in TOPICS)
    ))
