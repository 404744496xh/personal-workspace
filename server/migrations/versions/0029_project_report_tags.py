"""项目标签接管报告的参与判断

Revision ID: 0029_project_report_tags
Revises: 0028_api_source_order
Create Date: 2026-12-28
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_project_report_tags"
down_revision: str | None = "0028_api_source_order"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

projects = sa.table(
    "workspace_projects",
    sa.column("name", sa.String),
    sa.column("tags", sa.JSON),
    sa.column("report_excluded", sa.Boolean),
)

REPORT_TAG = "工作"


def _parse_tags(value: object) -> list[str]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    return [str(item) for item in value][:10]


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(projects.c.name, projects.c.tags, projects.c.report_excluded)
    ).fetchall()
    for name, raw_tags, excluded in rows:
        tags = _parse_tags(raw_tags)
        if excluded:
            # 原来不参与汇报的未打标项目（个人项目）默认归为「个人」
            if tags:
                continue
            tags.append("个人")
        else:
            # 原来参与汇报的项目补上「工作」标签，保持报告素材不变
            if REPORT_TAG in tags or len(tags) >= 10:
                continue
            tags.insert(0, REPORT_TAG)
        bind.execute(projects.update().where(projects.c.name == name).values(tags=tags))
    op.drop_column("workspace_projects", "report_excluded")


def downgrade() -> None:
    op.add_column(
        "workspace_projects",
        sa.Column("report_excluded", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(projects.c.name, projects.c.tags)).fetchall()
    for name, raw_tags in rows:
        tags = _parse_tags(raw_tags)
        bind.execute(
            projects.update()
            .where(projects.c.name == name)
            .values(report_excluded=REPORT_TAG not in tags)
        )
    op.alter_column("workspace_projects", "report_excluded", server_default=None)
