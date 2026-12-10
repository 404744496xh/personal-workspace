"""新增表：待办

Revision ID: 0002_todos
Revises: 0001_projects
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_todos"
down_revision: str | None = "0001_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_todos",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=True),
        sa.Column("module", sa.String(length=32), nullable=True),
        sa.Column("project_status", sa.String(length=20), nullable=True),
        sa.Column("reporter", sa.String(length=64), nullable=True),
        sa.Column("due_date", sa.String(length=10), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed", sa.Boolean(), nullable=False),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pinned", sa.Boolean(), nullable=False),
        sa.Column("recurrence", sa.String(length=16), nullable=False),
        sa.Column("series_id", sa.String(length=64), nullable=True),
        sa.Column("auto_generated", sa.Boolean(), nullable=False),
        sa.Column("generated_from", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_todos_owner", "workspace_todos", ["owner"])
    op.create_index("ix_workspace_todos_owner_created", "workspace_todos", ["owner", "created_at"])
    op.create_index("ix_workspace_todos_project", "workspace_todos", ["project"])
    op.create_index("ix_workspace_todos_series", "workspace_todos", ["series_id"])
    op.create_index("ix_workspace_todos_generated", "workspace_todos", ["generated_from"])


def downgrade() -> None:
    op.drop_table("workspace_todos")
