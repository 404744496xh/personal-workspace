"""新增表：项目 Git 历史

Revision ID: 0007_project_git
Revises: 0006_users_auth
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_project_git"
down_revision: str | None = "0006_users_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_project_git",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=False),
        sa.Column("commits", sa.JSON(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner", "project", name="uq_project_git_owner_project"),
    )
    op.create_index("ix_workspace_project_git_owner", "workspace_project_git", ["owner"])
    op.create_index("ix_workspace_project_git_project", "workspace_project_git", ["project"])


def downgrade() -> None:
    op.drop_table("workspace_project_git")
