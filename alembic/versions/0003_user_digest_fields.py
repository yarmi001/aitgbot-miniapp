"""Add digest fields to users

Revision ID: 0003_user_digest_fields
Revises: 0002_seed_topics
Create Date: 2026-06-25

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_user_digest_fields"
down_revision: Union[str, None] = "0002_seed_topics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("digest_time", sa.String(5), nullable=True, server_default="09:00"))
    op.add_column("users", sa.Column("digest_count", sa.Integer(), nullable=False, server_default="5"))
    op.add_column("users", sa.Column("last_digest_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_digest_at")
    op.drop_column("users", "digest_count")
    op.drop_column("users", "digest_time")
