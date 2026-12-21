"""附件上传与读取。

上传支持两种链路：
- 预签名直传：/attachments/presign → PUT 对象存储 → /attachments/complete（S3 后端）
- 服务端代理：POST /attachments（本地存储或客户端回退）
笔记里的文件 URL 是不带 API 前缀的 /attachments/{id}；S3 后端 302 到短时预签名 URL。
"""

import mimetypes
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, get_attachment_store
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore
from app.core.upload_token import sign_upload, verify_upload
from app.modules.attachments import service
from app.modules.attachments.models import Attachment
from app.modules.attachments.schemas import (
    AttachmentTextView,
    AttachmentView,
    CompleteUploadRequest,
    PresignRequest,
    PresignResponse,
)

api_router = APIRouter(prefix="/attachments", tags=["attachments"])
media_router = APIRouter(tags=["attachments"])


def _headers(filename: str, content_type: str, *, immutable: bool = False) -> dict[str, str]:
    inline = content_type in {*service.IMAGE_TYPES, "application/pdf"}
    return {
        "Content-Disposition": (
            f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(filename, safe='')}"
        ),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": (
            "private, max-age=31536000, immutable" if immutable else "private, max-age=3600"
        ),
    }


def _file_response(
    path, filename: str, content_type: str, *, immutable: bool = False
) -> FileResponse:
    return FileResponse(
        path,
        media_type=content_type,
        headers=_headers(filename, content_type, immutable=immutable),
    )


async def _serve_row(store: AttachmentStore, row: Attachment, *, immutable: bool = True):
    path = store.local_path(row.storage_key)
    if path is not None:
        if not path.is_file():
            raise ApiError(404, "ATTACHMENT_FILE_MISSING", "附件文件不存在")
        return _file_response(path, row.filename, row.content_type, immutable=immutable)
    url = await store.presigned_get(row.storage_key, row.filename, row.content_type)
    if url:
        return RedirectResponse(url, status_code=302)
    data = await store.get(row.storage_key)
    return Response(
        content=data,
        media_type=row.content_type,
        headers=_headers(row.filename, row.content_type, immutable=immutable),
    )


@api_router.post("", response_model=AttachmentView, summary="上传附件（服务端代理）")
async def upload_attachment(
    file: UploadFile = File(...),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
) -> AttachmentView:
    """multipart 字段 `file`，单个附件最大 32MB；由服务端写入对象存储 / 本地存储并登记元数据，返回附件信息。同一用户相同内容自动去重。"""
    data = await file.read(service.MAX_ATTACHMENT_BYTES + 1)
    if len(data) > service.MAX_ATTACHMENT_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "单个附件不能超过 32MB")
    row = await service.save(
        session,
        owner,
        store,
        file.filename or "attachment",
        file.content_type,
        data,
    )
    return AttachmentView(**service.view(row))


@api_router.post("/presign", response_model=PresignResponse, summary="申请附件预签名直传")
async def presign_attachment(
    payload: PresignRequest,
    request: Request,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
) -> PresignResponse:
    """检查同内容附件是否已存在（`mode=existing` 直接返回已有附件）；S3 后端返回预签名 PUT 地址、`method`、`headers`、完成令牌 `token` 与 `expiresIn`（`mode=direct`）；不支持预签名时返回 `mode=proxy`，客户端改走 `POST /attachments`。`sha256` 需为 64 位十六进制，`size` 最大 32MB。"""
    name, suffix, media_type, digest = service.validate_presign(
        payload.filename, payload.content_type, payload.size, payload.sha256
    )
    existing = await service.find_by_sha(session, owner, digest)
    if existing is not None:
        return PresignResponse(
            mode="existing",
            url=service.url_of(existing),
            attachment=AttachmentView(**service.view(existing)),
        )
    settings = request.app.state.settings
    key = service.storage_key_for(owner, digest, suffix)
    upload_url = await store.presigned_put(key, media_type, settings.s3_presign_expires)
    if not upload_url:
        return PresignResponse(mode="proxy")
    token = sign_upload(
        settings,
        {
            "owner": owner,
            "key": key,
            "filename": name,
            "content_type": media_type,
            "size": payload.size,
            "sha256": digest,
        },
        ttl=settings.s3_presign_expires,
    )
    return PresignResponse(
        mode="direct",
        upload_url=upload_url,
        method="PUT",
        headers={"Content-Type": media_type},
        token=token,
        expires_in=settings.s3_presign_expires,
    )


@api_router.post("/complete", response_model=AttachmentView, summary="完成附件预签名直传")
async def complete_attachment(
    payload: CompleteUploadRequest,
    request: Request,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
) -> AttachmentView:
    """提交 `presign` 返回的 `token`（HMAC 签名，含 owner / key / 大小 / sha256）；校验对象大小与 SHA-256 后落元数据，返回附件信息。令牌无效、过期或不属于当前用户返回 400 / 403。"""
    settings = request.app.state.settings
    data = verify_upload(settings, payload.token)
    if data.get("owner") != owner:
        raise ApiError(403, "FORBIDDEN", "上传令牌不属于当前用户")
    key = str(data.get("key") or "")
    if not key.startswith("attachments/"):
        raise ApiError(400, "UPLOAD_TOKEN_INVALID", "上传令牌无效或已过期")
    row = await service.complete_upload(
        session,
        owner,
        store,
        key=key,
        filename=str(data.get("filename") or "attachment"),
        content_type=str(data.get("content_type") or "application/octet-stream"),
        size=int(data.get("size") or 0),
        sha256=str(data.get("sha256") or ""),
    )
    return AttachmentView(**service.view(row))


@api_router.get("", response_model=list[AttachmentView], summary="查询附件列表")
async def list_attachments(
    keyword: str = Query(default="", description="按文件名搜索的关键词，最长 100 字符"),
    limit: int = Query(default=200, ge=1, le=500, description="返回条数，1–500"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[AttachmentView]:
    """按创建时间倒序返回当前用户附件，可用 `keyword` 按文件名过滤；`limit` 默认 200，范围 1–500。"""
    conditions = [Attachment.owner == owner]
    needle = keyword.strip()[:100]
    if needle:
        conditions.append(Attachment.filename.ilike(f"%{needle}%"))
    rows = await session.scalars(
        select(Attachment).where(*conditions).order_by(Attachment.created_at.desc()).limit(limit)
    )
    return [AttachmentView(**service.view(row)) for row in rows]


@api_router.get("/{attachment_id}/text", response_model=AttachmentTextView, summary="读取附件抽取文本")
async def attachment_text(
    attachment_id: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> AttachmentTextView:
    """返回附件 `textStatus`（`ready|truncated|pending|unsupported|empty`）与已抽取文本，供 RAG / AI 使用。"""
    row = await service.get(session, owner, attachment_id)
    return AttachmentTextView(
        id=row.id,
        text_status=row.text_status,
        text=row.text or "",
    )


@media_router.get("/attachments/{attachment_id}", summary="读取附件文件（不带 API 前缀）")
async def serve_attachment(
    attachment_id: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
):
    """笔记与正文引用的附件地址 `GET /attachments/{attachmentId}`。按 owner 鉴权：图片 / PDF 内联展示，其他类型作为下载；S3 后端 302 重定向到短时预签名 URL。"""
    row = await service.get(session, owner, attachment_id)
    return await _serve_row(store, row)


@media_router.get("/uploads/{filename}", summary="读取历史上传文件（不带 API 前缀）")
async def serve_legacy_upload(
    filename: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
):
    """兼容早期 `/uploads/{filename}` 图片地址：优先按附件元数据读取；未回填元数据的历史文件从 `data/uploads/` 返回（需登录）。"""
    row = await service.find_legacy(session, owner, filename)
    if row is not None:
        return await _serve_row(store, row, immutable=False)
    # 未回填的历史文件：文件还在 data/uploads/，按登录用户放行
    path = store.local_path(f"uploads/{filename}")
    if path is None or not path.is_file():
        raise ApiError.not_found()
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return _file_response(path, filename, content_type)
