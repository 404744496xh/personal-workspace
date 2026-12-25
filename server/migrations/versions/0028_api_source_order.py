"""API 请求保存 Swagger 文档顺序

Revision ID: 0028_api_source_order
Revises: 0027_split_notebook_tables
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_api_source_order"
down_revision: str | None = "0027_split_notebook_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_api_requests",
        sa.Column("source_order", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workspace_api_requests", "source_order")
