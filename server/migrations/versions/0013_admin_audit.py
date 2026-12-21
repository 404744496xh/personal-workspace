"""管理后台审计事件表

Revision ID: 0013_admin_audit
Revises: 0012_backups
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_admin_audit"
down_revision: str | None = "0012_backups"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_admin_audit",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("target", sa.String(length=120), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=False),
    )
    op.create_index(
        "ix_workspace_admin_audit_created_at",
        "workspace_admin_audit",
        ["created_at"],
    )
    op.create_index(
        "ix_workspace_admin_audit_category",
        "workspace_admin_audit",
        ["category"],
    )
    op.create_index(
        "ix_workspace_admin_audit_actor",
        "workspace_admin_audit",
        ["actor"],
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_admin_audit_actor", table_name="workspace_admin_audit")
    op.drop_index("ix_workspace_admin_audit_category", table_name="workspace_admin_audit")
    op.drop_index(
        "ix_workspace_admin_audit_created_at", table_name="workspace_admin_audit"
    )
    op.drop_table("workspace_admin_audit")
