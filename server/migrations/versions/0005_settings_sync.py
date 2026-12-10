"""新增表：设置、文档模板、变更日志

Revision ID: 0005_settings_sync
Revises: 0004_skills_agents
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_settings_sync"
down_revision: str | None = "0004_skills_agents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_settings",
        sa.Column("owner", sa.String(length=64), primary_key=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "workspace_note_templates",
        sa.Column("owner", sa.String(length=64), primary_key=True),
        sa.Column("templates", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "workspace_sync_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=True),
    )
    op.create_index("ix_workspace_sync_log_seq", "workspace_sync_log", ["seq"])
    op.create_index("ix_workspace_sync_log_owner", "workspace_sync_log", ["owner"])


def downgrade() -> None:
    op.drop_table("workspace_sync_log")
    op.drop_table("workspace_note_templates")
    op.drop_table("workspace_settings")
