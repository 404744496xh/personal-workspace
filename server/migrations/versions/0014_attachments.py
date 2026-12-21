"""附件元数据与内容寻址存储

Revision ID: 0014_attachments
Revises: 0013_admin_audit
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_attachments"
down_revision: str | None = "0013_admin_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_attachments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("origin", sa.String(length=16), nullable=False, server_default="USER"),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column(
            "text_status",
            sa.String(length=16),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner", "sha256", name="uq_attachment_owner_sha"),
    )
    op.create_index("ix_workspace_attachments_owner", "workspace_attachments", ["owner"])
    op.create_index("ix_workspace_attachments_sha256", "workspace_attachments", ["sha256"])


def downgrade() -> None:
    op.drop_index("ix_workspace_attachments_sha256", table_name="workspace_attachments")
    op.drop_index("ix_workspace_attachments_owner", table_name="workspace_attachments")
    op.drop_table("workspace_attachments")
