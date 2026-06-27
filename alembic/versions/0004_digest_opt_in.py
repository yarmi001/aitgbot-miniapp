"""Digest opt-in: drop digest_time default, nullify existing users.

Per stage 2 review (M2): users who only pressed /start get spammed by daily
digest at 09:00 UTC. Make the digest strictly opt-in.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_digest_opt_in"
down_revision: Union[str, None] = "0003_user_digest_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullify existing default values
    op.execute("UPDATE users SET digest_time = NULL")
    # Drop the column-level default so future inserts require explicit value
    op.alter_column(
        "users",
        "digest_time",
        existing_type=sa.String(5),
        nullable=True,
        server_default=None,
    )


def downgrade() -> None:
    op.alter_column(
        "users",
        "digest_time",
        existing_type=sa.String(5),
        nullable=True,
        server_default="09:00",
    )
