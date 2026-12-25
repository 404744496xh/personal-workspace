"""API 调试请求实体。params / headers 存 [{key, value, enabled}]。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class ApiRequest(Base):
    __tablename__ = "workspace_api_requests"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    project: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    group_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    method: Mapped[str] = mapped_column(String(10), default="GET")
    url: Mapped[str] = mapped_column(String(4096), default="")
    # 选中的项目环境名称（开发环境 / 测试环境 / 生产环境）；发送时用它拼相对路径
    environment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    params: Mapped[list] = mapped_column(JSON, default=list)
    headers: Mapped[list] = mapped_column(JSON, default=list)
    body_type: Mapped[str] = mapped_column(String(16), default="none")
    body: Mapped[str] = mapped_column(Text, default="")
    form_fields: Mapped[list] = mapped_column(JSON, default=list)
    auth: Mapped[dict] = mapped_column(JSON, default=dict)
    # Swagger / OpenAPI 导入时保留的接口说明、参数说明、请求体与响应文档
    docs: Mapped[dict] = mapped_column(JSON, default=dict)
    # MANUAL = 手动创建；SWAGGER = 从 Swagger / OpenAPI 导入
    source: Mapped[str] = mapped_column(String(16), default="MANUAL")
    source_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Swagger 文档中的接口顺序（从 0 开始）；手动创建为空
    source_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ApiCallHistory(Base):
    """API 发送历史，保存请求快照与响应元信息；每人保留最近 100 条。"""

    __tablename__ = "workspace_api_history"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    project: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    request_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    method: Mapped[str] = mapped_column(String(10), default="GET")
    url: Mapped[str] = mapped_column(String(4096), default="")
    environment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status_text: Mapped[str] = mapped_column(String(100), default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
