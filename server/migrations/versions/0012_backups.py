"""服务端备份快照表

Revision ID: 0012_backups
Revises: 0011_project_wiki
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_backups"
down_revision: str | None = "0011_project_wiki"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_backups",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_backups_owner", "workspace_backups", ["owner"])
    op.create_index(
        "ix_workspace_backups_created_at", "workspace_backups", ["created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_backups_created_at", table_name="workspace_backups")
    op.drop_index("ix_workspace_backups_owner", table_name="workspace_backups")
    op.drop_table("workspace_backups")
