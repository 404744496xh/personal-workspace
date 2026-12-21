"""学习笔记与学习图拆分独立表

Revision ID: 0027_split_notebook_tables
Revises: 0026_purpose
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_split_notebook_tables"
down_revision: str | None = "0026_purpose"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_notebook_notes",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_workspace_notebook_notes_owner",
        "workspace_notebook_notes",
        ["owner"],
    )
    op.create_table(
        "workspace_notebook_diagrams",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("scene", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_workspace_notebook_diagrams_owner",
        "workspace_notebook_diagrams",
        ["owner"],
    )

    # 把旧的 study 数据搬到独立表；学习笔记/学习图不再保留项目、标签、待办等文档字段
    op.execute(
        sa.text(
            """
            INSERT INTO workspace_notebook_notes
                (name, owner, title, content, summary, created_at, updated_at)
            SELECT name, owner, title, content, summary, created_at, updated_at
            FROM workspace_notes
            WHERE purpose = 'study'
            """
        )
    )
    op.execute(sa.text("DELETE FROM workspace_notes WHERE purpose = 'study'"))
    op.execute(
        sa.text(
            """
            INSERT INTO workspace_notebook_diagrams
                (name, owner, title, scene, created_at, updated_at)
            SELECT name, owner, title, scene, created_at, updated_at
            FROM workspace_diagrams
            WHERE purpose = 'study'
            """
        )
    )
    op.execute(sa.text("DELETE FROM workspace_diagrams WHERE purpose = 'study'"))

    op.drop_column("workspace_notes", "purpose")
    op.drop_column("workspace_diagrams", "purpose")


def downgrade() -> None:
    op.add_column(
        "workspace_notes",
        sa.Column("purpose", sa.String(length=16), nullable=False, server_default="work"),
    )
    op.add_column(
        "workspace_diagrams",
        sa.Column("purpose", sa.String(length=16), nullable=False, server_default="work"),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO workspace_notes
                (name, owner, title, content, summary, tags, project, module,
                 todos, purpose, created_at, updated_at)
            SELECT name, owner, title, content, summary, '[]', NULL, NULL,
                   '[]', 'study', created_at, updated_at
            FROM workspace_notebook_notes
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO workspace_diagrams
                (name, owner, title, scene, project, module, todos, purpose,
                 created_at, updated_at)
            SELECT name, owner, title, scene, NULL, NULL, '[]', 'study',
                   created_at, updated_at
            FROM workspace_notebook_diagrams
            """
        )
    )
    op.drop_index(
        "ix_workspace_notebook_diagrams_owner",
        table_name="workspace_notebook_diagrams",
    )
    op.drop_table("workspace_notebook_diagrams")
    op.drop_index(
        "ix_workspace_notebook_notes_owner", table_name="workspace_notebook_notes"
    )
    op.drop_table("workspace_notebook_notes")
