"""图（Excalidraw 白板）

Revision ID: 0010_diagrams
Revises: 0009_git_branches
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_diagrams"
down_revision: str | None = "0009_git_branches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_diagrams",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("scene", sa.Text(), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=True),
        sa.Column("module", sa.String(length=32), nullable=True),
        sa.Column("todos", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_diagrams_owner", "workspace_diagrams", ["owner"])
    op.create_index("ix_workspace_diagrams_project", "workspace_diagrams", ["project"])
    op.create_index("ix_workspace_diagrams_updated_at", "workspace_diagrams", ["updated_at"])


def downgrade() -> None:
    op.drop_index("ix_workspace_diagrams_updated_at", table_name="workspace_diagrams")
    op.drop_index("ix_workspace_diagrams_project", table_name="workspace_diagrams")
    op.drop_index("ix_workspace_diagrams_owner", table_name="workspace_diagrams")
    op.drop_table("workspace_diagrams")
