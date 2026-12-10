"""文档模板按用户存一份，null 表示从没保存过，空列表表示主动删光。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class NoteTemplateSet(Base):
    __tablename__ = "workspace_note_templates"

    owner: Mapped[str] = mapped_column(String(64), primary_key=True)
    templates: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
