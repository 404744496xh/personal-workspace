"""附件：内容寻址存储、去重、文本提取。

存储布局：data/attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>（本地）
或对象存储 bucket 内的同一 key；同一用户相同内容只存一份。
filename/content_type 只做展示和下载头使用。
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore
from app.modules.attachments.models import Attachment

MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024
# 单个附件抽出的文本上限，避免把几十 MB 的日志整段塞进数据库
MAX_TEXT_BYTES = 2 * 1024 * 1024

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp"}
PENDING_SUFFIXES = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
}
TEXT_SUFFIXES = {
    ".md",
    ".markdown",
    ".txt",
    ".log",
    ".csv",
    ".tsv",
    ".json",
    ".jsonc",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".htm",
    ".ini",
    ".cfg",
    ".conf",
    ".toml",
    ".sql",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".vue",
    ".java",
    ".kt",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".swift",
    ".sh",
    ".bash",
    ".bat",
    ".cmd",
    ".ps1",
    ".diff",
    ".patch",
}
ALLOWED_SUFFIXES = IMAGE_SUFFIXES | PENDING_SUFFIXES | TEXT_SUFFIXES
UNSAFE_NAME = re.compile(r"[\x00-\x1f\x7f]")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def _clean_filename(raw: str | None) -> str:
    name = Path((raw or "").strip()).name
    name = UNSAFE_NAME.sub("", name).strip()
    return name[:255] or "attachment"


def _suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return suffix if 1 < len(suffix) <= 12 else ""


def _content_type(filename: str, fallback: str | None) -> str:
    guessed = mimetypes.guess_type(filename)[0]
    value = guessed or (fallback or "").strip() or "application/octet-stream"
    if "/" not in value:
        value = "application/octet-stream"
    return value[:128]


def _ensure_allowed(suffix: str, content_type: str) -> None:
    if suffix in ALLOWED_SUFFIXES or content_type in IMAGE_TYPES:
        return
    if content_type.startswith("text/"):
        return
    raise ApiError.bad_request("不支持的文件类型")


def storage_key_for(owner: str, digest: str, suffix: str) -> str:
    owner_hash = hashlib.sha256(owner.encode("utf-8")).hexdigest()[:16]
    return f"attachments/{owner_hash}/{digest[:2]}/{digest}{suffix}"


def validate_presign(
    filename: str, content_type: str | None, size: int, sha256: str
) -> tuple[str, str, str, str]:
    name = _clean_filename(filename)
    suffix = _suffix(name)
    media_type = _content_type(name, content_type)
    _ensure_allowed(suffix, media_type)
    if size < 1 or size > MAX_ATTACHMENT_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "单个附件大小需在 1B 到 32MB 之间")
    digest = (sha256 or "").strip().lower()
    if not SHA256_PATTERN.fullmatch(digest):
        raise ApiError.bad_request("sha256 格式不正确")
    return name, suffix, media_type, digest


def extract_text(data: bytes, filename: str, content_type: str) -> tuple[str | None, str]:
    """抽文本，返回 (text, status)。

    只处理文本类文件；PDF/Office 标记 pending，等后续接解析器；图片等暂不支持。
    """
    suffix = _suffix(filename)
    is_text = (
        suffix in TEXT_SUFFIXES
        or content_type.startswith("text/")
        or content_type
        in {
            "application/json",
            "application/xml",
            "application/x-yaml",
            "application/javascript",
        }
    )
    if is_text:
        text = data.decode("utf-8-sig", errors="replace")
        if not text.strip():
            return None, "empty"
        encoded = text.encode("utf-8")
        if len(encoded) > MAX_TEXT_BYTES:
            # 按字节截断，保证落库体积可控
            return encoded[:MAX_TEXT_BYTES].decode("utf-8", errors="ignore"), "truncated"
        return text, "ready"
    if suffix in PENDING_SUFFIXES:
        return None, "pending"
    return None, "unsupported"


def url_of(row: Attachment) -> str:
    return f"/attachments/{row.id}"


def view(row: Attachment) -> dict:
    return {
        "id": row.id,
        "url": url_of(row),
        "filename": row.filename,
        "contentType": row.content_type,
        "size": row.size,
        "sha256": row.sha256,
        "textStatus": row.text_status,
        "createdAt": isoformat(row.created_at) or "",
    }


async def read(store: AttachmentStore, row: Attachment) -> bytes:
    return await store.get(row.storage_key)


async def get(session: AsyncSession, owner: str, attachment_id: str) -> Attachment:
    row = await session.scalar(
        select(Attachment).where(Attachment.owner == owner, Attachment.id == attachment_id)
    )
    if row is None:
        raise ApiError.not_found()
    return row


async def find(session: AsyncSession, owner: str, attachment_id: str) -> Attachment | None:
    return await session.scalar(
        select(Attachment).where(Attachment.owner == owner, Attachment.id == attachment_id)
    )


async def find_by_sha(session: AsyncSession, owner: str, sha256: str) -> Attachment | None:
    return await session.scalar(
        select(Attachment).where(Attachment.owner == owner, Attachment.sha256 == sha256)
    )


async def find_legacy(session: AsyncSession, owner: str, filename: str) -> Attachment | None:
    return await session.scalar(
        select(Attachment).where(
            Attachment.owner == owner,
            Attachment.storage_key == f"uploads/{filename}",
        )
    )


async def _create_row(
    session: AsyncSession,
    owner: str,
    *,
    key: str,
    filename: str,
    content_type: str,
    data: bytes,
    sha256: str,
    origin: str,
    created_at: datetime | None,
) -> Attachment:
    name = _clean_filename(filename)
    media_type = _content_type(name, content_type)
    text, status = extract_text(data, name, media_type)
    row = Attachment(
        id=str(uuid4()),
        owner=owner,
        filename=name,
        content_type=media_type,
        size=len(data),
        sha256=sha256,
        storage_key=key,
        origin=origin,
        text=text,
        text_status=status,
        created_at=created_at or utcnow(),
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    if row.text_status in {"ready", "truncated"}:
        from app.modules.rag import service as rag

        await rag.safe_index_attachment(session, row)
    return row


async def save(
    session: AsyncSession,
    owner: str,
    store: AttachmentStore,
    filename: str,
    content_type: str | None,
    data: bytes,
    *,
    origin: str = "USER",
    storage_key: str | None = None,
    created_at: datetime | None = None,
    strict: bool = True,
) -> Attachment:
    if not data:
        raise ApiError.bad_request("文件内容为空")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "单个附件不能超过 32MB")

    name = _clean_filename(filename)
    suffix = _suffix(name)
    media_type = _content_type(name, content_type)
    if strict:
        _ensure_allowed(suffix, media_type)
    digest = hashlib.sha256(data).hexdigest()

    existing = await find_by_sha(session, owner, digest)
    if existing is not None:
        if not await store.exists(existing.storage_key):
            await store.put(existing.storage_key, data, existing.content_type)
        return existing

    key = storage_key or storage_key_for(owner, digest, suffix)
    if not await store.exists(key):
        await store.put(key, data, media_type)
    return await _create_row(
        session,
        owner,
        key=key,
        filename=name,
        content_type=media_type,
        data=data,
        sha256=digest,
        origin=origin,
        created_at=created_at,
    )


async def complete_upload(
    session: AsyncSession,
    owner: str,
    store: AttachmentStore,
    *,
    key: str,
    filename: str,
    content_type: str,
    size: int,
    sha256: str,
) -> Attachment:
    """预签名直传完成：下载校验大小/SHA-256，再落元数据。"""
    digest = sha256.lower()
    existing = await find_by_sha(session, owner, digest)
    if existing is not None:
        if existing.storage_key != key and await store.exists(key):
            await store.delete(key)
        return existing

    try:
        data = await store.get(key)
    except ApiError as error:
        raise ApiError(400, "UPLOAD_MISSING", "文件尚未上传完成") from error
    actual = hashlib.sha256(data).hexdigest()
    if len(data) != size or actual != digest:
        await store.delete(key)
        raise ApiError(400, "UPLOAD_INVALID", "上传文件大小或校验和不一致")
    return await _create_row(
        session,
        owner,
        key=key,
        filename=filename,
        content_type=content_type,
        data=data,
        sha256=digest,
        origin="USER",
        created_at=None,
    )


async def backfill_legacy(
    session: AsyncSession, owner: str, store: AttachmentStore
) -> dict[str, int]:
    """给 data/uploads/ 里的历史文件补元数据和文本，文件保持原位。

    已经是新附件（相同 sha）的跳过；重复执行安全。
    """
    root = store.local_path("uploads")
    if root is None or not root.is_dir():
        return {"indexed": 0, "skipped": 0, "failed": 0}
    indexed = skipped = failed = 0
    for path in sorted(root.iterdir()):
        if not path.is_file():
            continue
        relative = f"uploads/{path.name}"
        existing = await session.scalar(
            select(Attachment.id).where(
                Attachment.owner == owner, Attachment.storage_key == relative
            )
        )
        if existing is not None:
            skipped += 1
            continue
        try:
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            same = await find_by_sha(session, owner, digest)
            if same is not None:
                skipped += 1
                continue
            created = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            await save(
                session,
                owner,
                store,
                path.name,
                None,
                data,
                origin="LEGACY",
                storage_key=relative,
                created_at=created,
                strict=False,
            )
            indexed += 1
        except Exception:  # noqa: BLE001 - 单个坏文件不影响其他文件
            failed += 1
    return {"indexed": indexed, "skipped": skipped, "failed": failed}
