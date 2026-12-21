"""项目 Swagger 同步地址

Revision ID: 0023_project_swagger_url
Revises: 0022_vault
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_project_swagger_url"
down_revision: str | None = "0022_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_projects",
        sa.Column("swagger_url", sa.String(length=2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workspace_projects", "swagger_url")
