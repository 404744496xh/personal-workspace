"""笔记树：文件夹与文档/图归属

Revision ID: 0025_notebook
Revises: 0024_api_docs
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_notebook"
down_revision: str | None = "0024_api_docs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_notebook_folders",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("parent_id", sa.String(length=64), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_workspace_notebook_folders_owner",
        "workspace_notebook_folders",
        ["owner"],
    )
    op.create_index(
        "ix_workspace_notebook_folders_parent_id",
        "workspace_notebook_folders",
        ["parent_id"],
    )
    op.create_table(
        "workspace_notebook_items",
        sa.Column("owner", sa.String(length=64), primary_key=True),
        sa.Column("kind", sa.String(length=16), primary_key=True),
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("folder_id", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_workspace_notebook_items_folder_id",
        "workspace_notebook_items",
        ["folder_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workspace_notebook_items_folder_id", table_name="workspace_notebook_items"
    )
    op.drop_table("workspace_notebook_items")
    op.drop_index(
        "ix_workspace_notebook_folders_parent_id", table_name="workspace_notebook_folders"
    )
    op.drop_index(
        "ix_workspace_notebook_folders_owner", table_name="workspace_notebook_folders"
    )
    op.drop_table("workspace_notebook_folders")
