"""项目 Wiki 生成状态

Revision ID: 0017_wiki_state
Revises: 0016_chunks
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_wiki_state"
down_revision: str | None = "0016_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_project_wiki_state",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=False),
        sa.Column("repo", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("revision", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("inventory", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner",
            "project",
            "repo",
            name="uq_project_wiki_state_owner_project_repo",
        ),
    )
    op.create_index(
        "ix_workspace_project_wiki_state_owner",
        "workspace_project_wiki_state",
        ["owner"],
    )
    op.create_index(
        "ix_workspace_project_wiki_state_project",
        "workspace_project_wiki_state",
        ["project"],
    )
    op.create_index(
        "ix_workspace_project_wiki_state_repo",
        "workspace_project_wiki_state",
        ["repo"],
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_project_wiki_state_repo", table_name="workspace_project_wiki_state")
    op.drop_index("ix_workspace_project_wiki_state_project", table_name="workspace_project_wiki_state")
    op.drop_index("ix_workspace_project_wiki_state_owner", table_name="workspace_project_wiki_state")
    op.drop_table("workspace_project_wiki_state")
