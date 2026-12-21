"""保险箱：服务端只保存密文与密钥包裹结果，看不到主密码和明文。

表里刻意没有标题、分类等明文字段，避免任何服务端功能（搜索 / 报告 / AI）
有机会读到；AES-GCM 加解密全部在浏览器完成。
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class Vault(Base):
    __tablename__ = "workspace_vaults"

    owner: Mapped[str] = mapped_column(String(64), primary_key=True)
    kdf: Mapped[str] = mapped_column(String(32), default="PBKDF2-SHA256")
    iterations: Mapped[int] = mapped_column(Integer, default=600_000)
    # 以下两项都是客户端生成的 base64 不透明数据，服务端只做格式校验
    salt: Mapped[str] = mapped_column(String(256))
    wrapped_key: Mapped[str] = mapped_column(Text)
    key_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class VaultItem(Base):
    __tablename__ = "workspace_vault_items"

    # 客户端生成 UUID，用于加密 AAD 绑定，避免密文被换到别的条目上仍能解开
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
