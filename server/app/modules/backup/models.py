"""服务端备份快照。ZIP 文件存在 data/backups/<name>.zip，这里只记元数据。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class WorkspaceBackup(Base):
    __tablename__ = "workspace_backups"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    # MANUAL 手动、AUTO 自动、PRE_RESTORE 恢复前自动生成
    kind: Mapped[str] = mapped_column(String(20), default="MANUAL")
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
