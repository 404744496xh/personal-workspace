"""用户头像

Revision ID: 0018_user_avatar
Revises: 0017_wiki_state
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_user_avatar"
down_revision: str | None = "0017_wiki_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_users",
        sa.Column("avatar", sa.String(length=2048), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("workspace_users", "avatar")
