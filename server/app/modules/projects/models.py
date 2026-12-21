"""项目领域模型：项目、项目 Agent 说明、Git 历史。"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

"""项目实体。

列表类字段用 JSON 存储：数据量小、只整体读写，拆表没有收益。
"""





class Project(Base):
    __tablename__ = "workspace_projects"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    modules: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="NOT_STARTED")
    # [{ "status": "DEV", "startedAt": "..." }]，按时间顺序
    status_history: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # [{name, url}]，默认开发环境 / 测试环境 / 生产环境；供 API 调试拼接 baseUrl
    environments: Mapped[list] = mapped_column(JSON, default=list)
    # Swagger / OpenAPI 同步地址；可为相对路径（按环境 URL 拼接）或完整地址
    swagger_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    # [{id, name, platform, url, branch, localPath}]，一个项目可以有多个仓库
    repos: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(16), default="USER")
    report_excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


"""项目级 Agent 说明，一个项目一条，按项目 name 关联。"""





class ProjectAgents(Base):
    __tablename__ = "workspace_project_agents"
    __table_args__ = (UniqueConstraint("owner", "project", name="uq_project_agents_owner_project"),)

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


"""项目级 Git 历史：按仓库存，一个项目可以有多个仓库各一份。"""





class ProjectGitHistory(Base):
    __tablename__ = "workspace_project_git"
    __table_args__ = (
        UniqueConstraint(
            "owner", "project", "repo", name="uq_project_git_owner_project_repo"
        ),
    )

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)
    # 对应项目 repos[].id；旧数据为空串
    repo: Mapped[str] = mapped_column(String(64), default="", index=True)
    # [{hash, parents, author, authoredAt, subject, refs, files}]，由前端解析或本机同步写入
    commits: Mapped[list] = mapped_column(JSON, default=list)
    # [{name, remote, current, tip, ahead, behind}]，仅本机同步时写入
    branches: Mapped[list] = mapped_column(JSON, default=list)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
