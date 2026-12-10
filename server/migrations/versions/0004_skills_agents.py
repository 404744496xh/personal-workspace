"""新增表：技能与项目 Agent

Revision ID: 0004_skills_agents
Revises: 0003_notes_commands
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_skills_agents"
down_revision: str | None = "0003_notes_commands"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_skills",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("projects", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_skills_owner", "workspace_skills", ["owner"])
    op.create_index("ix_workspace_skills_slug", "workspace_skills", ["slug"])

    op.create_table(
        "workspace_project_agents",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner", "project", name="uq_project_agents_owner_project"),
    )
    op.create_index("ix_workspace_project_agents_owner", "workspace_project_agents", ["owner"])
    op.create_index(
        "ix_workspace_project_agents_project", "workspace_project_agents", ["project"]
    )


def downgrade() -> None:
    op.drop_table("workspace_project_agents")
    op.drop_table("workspace_skills")
