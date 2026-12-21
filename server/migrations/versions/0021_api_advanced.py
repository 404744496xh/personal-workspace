"""API 请求认证/分组/表单与发送历史

Revision ID: 0021_api_advanced
Revises: 0020_project_envs_api_sync
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_api_advanced"
down_revision: str | None = "0020_project_envs_api_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_api_requests", sa.Column("group_name", sa.String(length=32), nullable=True)
    )
    op.add_column("workspace_api_requests", sa.Column("form_fields", sa.JSON(), nullable=True))
    op.add_column("workspace_api_requests", sa.Column("auth", sa.JSON(), nullable=True))
    op.create_table(
        "workspace_api_history",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=True),
        sa.Column("request_name", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("method", sa.String(length=10), nullable=False, server_default="GET"),
        sa.Column("url", sa.String(length=4096), nullable=False, server_default=""),
        sa.Column("environment", sa.String(length=32), nullable=True),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("status_text", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_api_history_owner", "workspace_api_history", ["owner"])
    op.create_index("ix_workspace_api_history_project", "workspace_api_history", ["project"])
    op.create_index(
        "ix_workspace_api_history_created_at", "workspace_api_history", ["created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_api_history_created_at", table_name="workspace_api_history")
    op.drop_index("ix_workspace_api_history_project", table_name="workspace_api_history")
    op.drop_index("ix_workspace_api_history_owner", table_name="workspace_api_history")
    op.drop_table("workspace_api_history")
    op.drop_column("workspace_api_requests", "auth")
    op.drop_column("workspace_api_requests", "form_fields")
    op.drop_column("workspace_api_requests", "group_name")
