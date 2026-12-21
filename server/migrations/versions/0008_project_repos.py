"""项目仓库列表 + Git 历史按仓库拆分

- workspace_projects 新增 repos JSON 列
- workspace_project_git 新增 repo 列（旧数据空串），唯一键改为 (owner, project, repo)

Revision ID: 0008_project_repos
Revises: 0007_project_git
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_project_repos"
down_revision: str | None = "0007_project_git"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_projects",
        sa.Column("repos", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "workspace_project_git",
        sa.Column("repo", sa.String(length=64), nullable=False, server_default=""),
    )
    op.create_index(
        "ix_workspace_project_git_repo", "workspace_project_git", ["repo"]
    )
    # SQLite 不支持直接删约束，batch 模式会自动重建表
    with op.batch_alter_table("workspace_project_git") as batch:
        batch.drop_constraint("uq_project_git_owner_project", type_="unique")
        batch.create_unique_constraint(
            "uq_project_git_owner_project_repo", ["owner", "project", "repo"]
        )


def downgrade() -> None:
    with op.batch_alter_table("workspace_project_git") as batch:
        batch.drop_constraint("uq_project_git_owner_project_repo", type_="unique")
        batch.create_unique_constraint(
            "uq_project_git_owner_project", ["owner", "project"]
        )
    op.drop_index("ix_workspace_project_git_repo", table_name="workspace_project_git")
    op.drop_column("workspace_project_git", "repo")
    op.drop_column("workspace_projects", "repos")
