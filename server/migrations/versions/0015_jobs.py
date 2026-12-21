"""异步任务表

Revision ID: 0015_jobs
Revises: 0014_attachments
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_jobs"
down_revision: str | None = "0014_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("result", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("progress", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=64), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_jobs_owner", "workspace_jobs", ["owner"])
    op.create_index("ix_workspace_jobs_kind", "workspace_jobs", ["kind"])
    op.create_index("ix_workspace_jobs_subject", "workspace_jobs", ["subject"])
    op.create_index("ix_workspace_jobs_status", "workspace_jobs", ["status"])
    op.create_index("ix_workspace_jobs_status_run_at", "workspace_jobs", ["status", "run_at"])


def downgrade() -> None:
    op.drop_index("ix_workspace_jobs_status_run_at", table_name="workspace_jobs")
    op.drop_index("ix_workspace_jobs_status", table_name="workspace_jobs")
    op.drop_index("ix_workspace_jobs_subject", table_name="workspace_jobs")
    op.drop_index("ix_workspace_jobs_kind", table_name="workspace_jobs")
    op.drop_index("ix_workspace_jobs_owner", table_name="workspace_jobs")
    op.drop_table("workspace_jobs")
