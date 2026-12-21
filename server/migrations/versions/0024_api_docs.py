"""API 请求保存 Swagger 接口文档信息

Revision ID: 0024_api_docs
Revises: 0023_project_swagger_url
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_api_docs"
down_revision: str | None = "0023_project_swagger_url"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("workspace_api_requests", sa.Column("docs", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("workspace_api_requests", "docs")
