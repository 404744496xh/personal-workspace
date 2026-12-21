"""API 调试请求

Revision ID: 0019_api_requests
Revises: 0018_user_avatar
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_api_requests"
down_revision: str | None = "0018_user_avatar"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_api_requests",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=False, server_default="GET"),
        sa.Column("url", sa.String(length=4096), nullable=False, server_default=""),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("headers", sa.JSON(), nullable=False),
        sa.Column("body_type", sa.String(length=10), nullable=False, server_default="none"),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_workspace_api_requests_owner", "workspace_api_requests", ["owner"]
    )
    op.create_index(
        "ix_workspace_api_requests_project", "workspace_api_requests", ["project"]
    )
    op.create_index(
        "ix_workspace_api_requests_updated_at",
        "workspace_api_requests",
        ["updated_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workspace_api_requests_updated_at", table_name="workspace_api_requests"
    )
    op.drop_index(
        "ix_workspace_api_requests_project", table_name="workspace_api_requests"
    )
    op.drop_index(
        "ix_workspace_api_requests_owner", table_name="workspace_api_requests"
    )
    op.drop_table("workspace_api_requests")
