"""项目 Git 历史增加分支列表与提交文件变更

Revision ID: 0009_git_branches
Revises: 0008_project_repos
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_git_branches"
down_revision: str | None = "0008_project_repos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_project_git",
        sa.Column("branches", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("workspace_project_git", "branches")
