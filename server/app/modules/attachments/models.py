"""附件元数据。

文件本体按内容寻址存到 data/attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>；
同一用户重复上传相同内容只保留一行。text / text_status 是后续 RAG 分块与
向量化的输入，元数据本身不存文件二进制。
"""

from datetime import datetime

from sqlalchemy import DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class Attachment(Base):
    __tablename__ = "workspace_attachments"
    __table_args__ = (UniqueConstraint("owner", "sha256", name="uq_attachment_owner_sha"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(128))
    size: Mapped[int] = mapped_column()
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    # 相对 WORKSPACE_DATA_DIR 的路径；用户附件指向 attachments/...，历史文件指向 uploads/...
    storage_key: Mapped[str] = mapped_column(String(500))
    # USER 新上传；LEGACY 从旧 uploads/ 回填
    origin: Mapped[str] = mapped_column(String(16), default="USER")
    # 可检索文本；text_status: ready | truncated | pending | unsupported | empty
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
