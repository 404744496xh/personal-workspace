"""文档领域模型：文档与文档模板。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

"""文档实体。content 是 Markdown，todos 存关联待办的 name 列表。"""





class Note(Base):
    __tablename__ = "workspace_notes"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    project: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    module: Mapped[str | None] = mapped_column(String(32), nullable=True)
    todos: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


"""文档模板按用户存一份，null 表示从没保存过，空列表表示主动删光。"""





class NoteTemplateSet(Base):
    __tablename__ = "workspace_note_templates"

    owner: Mapped[str] = mapped_column(String(64), primary_key=True)
    templates: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
