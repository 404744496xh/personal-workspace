"""项目架构页（archify 生成的 standalone HTML）

Revision ID: 0011_project_wiki
Revises: 0010_diagrams
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_project_wiki"
down_revision: str | None = "0010_diagrams"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_project_wiki",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("project", sa.String(length=64), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("module", sa.String(length=32), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("html", sa.Text(), nullable=False),
        sa.Column("repo", sa.String(length=64), nullable=True),
        sa.Column("revision", sa.String(length=64), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner", "project", "slug", name="uq_project_wiki_owner_project_slug"
        ),
    )
    op.create_index(
        "ix_workspace_project_wiki_owner", "workspace_project_wiki", ["owner"]
    )
    op.create_index(
        "ix_workspace_project_wiki_project", "workspace_project_wiki", ["project"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workspace_project_wiki_project", table_name="workspace_project_wiki"
    )
    op.drop_index(
        "ix_workspace_project_wiki_owner", table_name="workspace_project_wiki"
    )
    op.drop_table("workspace_project_wiki")
