"""项目环境 URL 与 API Swagger 同步字段

Revision ID: 0020_project_envs_api_sync
Revises: 0019_api_requests
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_project_envs_api_sync"
down_revision: str | None = "0019_api_requests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_ENVIRONMENTS = [
    {"name": "开发环境", "url": ""},
    {"name": "测试环境", "url": ""},
    {"name": "生产环境", "url": ""},
]


def upgrade() -> None:
    op.add_column("workspace_projects", sa.Column("environments", sa.JSON(), nullable=True))
    projects = sa.table(
        "workspace_projects",
        sa.column("name", sa.String),
        sa.column("links", sa.JSON),
        sa.column("environments", sa.JSON),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(projects.c.name, projects.c.links)).fetchall()
    for name, links in rows:
        environments = [dict(item) for item in DEFAULT_ENVIRONMENTS]
        for index, link in enumerate(links if isinstance(links, list) else []):
            text = str(link or "").strip()
            if text:
                environments.append({"name": f"原链接 {index + 1}", "url": text})
        bind.execute(
            sa.update(projects)
            .where(projects.c.name == name)
            .values(environments=environments[:10])
        )
    op.drop_column("workspace_projects", "links")

    op.add_column(
        "workspace_api_requests",
        sa.Column("environment", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "workspace_api_requests",
        sa.Column(
            "source", sa.String(length=16), nullable=False, server_default="MANUAL"
        ),
    )
    op.add_column(
        "workspace_api_requests",
        sa.Column("source_key", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "workspace_api_requests",
        sa.Column("source_url", sa.String(length=2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workspace_api_requests", "source_url")
    op.drop_column("workspace_api_requests", "source_key")
    op.drop_column("workspace_api_requests", "source")
    op.drop_column("workspace_api_requests", "environment")

    op.add_column("workspace_projects", sa.Column("links", sa.JSON(), nullable=True))
    projects = sa.table(
        "workspace_projects",
        sa.column("name", sa.String),
        sa.column("links", sa.JSON),
        sa.column("environments", sa.JSON),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(projects.c.name, projects.c.environments)).fetchall()
    for name, environments in rows:
        links = [
            str(item.get("url") or "").strip()
            for item in (environments or [])
            if isinstance(item, dict) and str(item.get("url") or "").strip()
        ]
        bind.execute(
            sa.update(projects).where(projects.c.name == name).values(links=links)
        )
    op.drop_column("workspace_projects", "environments")
