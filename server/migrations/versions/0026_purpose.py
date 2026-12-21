"""文档与图按用途区分：work 应用 / study 学习

Revision ID: 0026_purpose
Revises: 0025_notebook
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_purpose"
down_revision: str | None = "0025_notebook"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_notes",
        sa.Column("purpose", sa.String(length=16), nullable=False, server_default="work"),
    )
    op.add_column(
        "workspace_diagrams",
        sa.Column("purpose", sa.String(length=16), nullable=False, server_default="work"),
    )


def downgrade() -> None:
    op.drop_column("workspace_diagrams", "purpose")
    op.drop_column("workspace_notes", "purpose")
