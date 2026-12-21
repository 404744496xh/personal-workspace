"""RAG 检索块。

按来源（笔记/附件）切块，BM25 检索先用纯 Python 在个人规模内跑；
后续接 pgvector 时只需要把 embedding 和检索实现换掉，表和 API 不变。
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class Chunk(Base):
    __tablename__ = "workspace_chunks"
    __table_args__ = (
        UniqueConstraint(
            "owner",
            "source_type",
            "source_id",
            "chunk_index",
            name="uq_chunk_owner_source_index",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    source_type: Mapped[str] = mapped_column(String(16), index=True)
    source_id: Mapped[str] = mapped_column(String(64), index=True)
    source_title: Mapped[str] = mapped_column(String(200), default="")
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, default="")
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
