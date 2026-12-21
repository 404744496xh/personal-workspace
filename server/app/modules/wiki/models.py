"""项目架构页：一份 archify 生成的 standalone HTML，一个 slug 一行。

HTML 单张 ~850KB（内联 SVG/CSS/JS），存 Text；列表接口不返回正文。
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class ProjectWiki(Base):
    __tablename__ = "workspace_project_wiki"
    __table_args__ = (
        UniqueConstraint(
            "owner", "project", "slug", name="uq_project_wiki_owner_project_slug"
        ),
    )

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)
    # 页面标识，由生成方固定：overview / module-<模块> / flow-<流程>
    slug: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    # overview | module | flow | data | schema
    kind: Mapped[str] = mapped_column(String(16), default="module")
    module: Mapped[str | None] = mapped_column(String(32), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    html: Mapped[str] = mapped_column(Text, default="")
    # 对应项目 repos[].id 与生成时的提交
    repo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ProjectWikiState(Base):
    """某项目某仓库最近一次 Wiki 生成时的规划信息，用于检测变更和增量更新。"""

    __tablename__ = "workspace_project_wiki_state"
    __table_args__ = (
        UniqueConstraint(
            "owner", "project", "repo", name="uq_project_wiki_state_owner_project_repo"
        ),
    )

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)
    repo: Mapped[str] = mapped_column(String(64), default="", index=True)
    revision: Mapped[str] = mapped_column(String(64), default="")
    inventory: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
