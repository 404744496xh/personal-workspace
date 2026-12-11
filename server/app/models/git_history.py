"""项目级 Git 历史，一个项目一条，提交列表整体覆盖保存。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class ProjectGitHistory(Base):
    __tablename__ = "workspace_project_git"
    __table_args__ = (
        UniqueConstraint("owner", "project", name="uq_project_git_owner_project"),
    )

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)
    # [{hash, parents, author, authoredAt, subject, refs}]，由前端解析 git log 后上传
    commits: Mapped[list] = mapped_column(JSON, default=list)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
