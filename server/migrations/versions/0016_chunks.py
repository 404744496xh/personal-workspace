"""RAG 检索块表

Revision ID: 0016_chunks
Revises: 0015_jobs
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_chunks"
down_revision: str | None = "0015_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_chunks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("source_title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner",
            "source_type",
            "source_id",
            "chunk_index",
            name="uq_chunk_owner_source_index",
        ),
    )
    op.create_index("ix_workspace_chunks_owner", "workspace_chunks", ["owner"])
    op.create_index("ix_workspace_chunks_source_type", "workspace_chunks", ["source_type"])
    op.create_index("ix_workspace_chunks_source_id", "workspace_chunks", ["source_id"])


def downgrade() -> None:
    op.drop_index("ix_workspace_chunks_source_id", table_name="workspace_chunks")
    op.drop_index("ix_workspace_chunks_source_type", table_name="workspace_chunks")
    op.drop_index("ix_workspace_chunks_owner", table_name="workspace_chunks")
    op.drop_table("workspace_chunks")
