"""图片上传兼容入口。

新代码用 `/attachments`；这里保留旧 URL，但文件也走内容寻址存储和附件元数据，
这样历史图片接口上传的图片同样能被后续 RAG 索引。
"""

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, get_attachment_store
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore
from app.modules.attachments import service as attachments

router = APIRouter(prefix="/images", tags=["images"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


@router.post("", summary="上传图片（旧入口兼容）")
async def upload_image(
    file: UploadFile = File(...),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    store: AttachmentStore = Depends(get_attachment_store),
) -> dict[str, str]:
    """multipart 字段 `file`，仅支持 png/jpg/jpeg/gif/webp/bmp 且最大 8MB；返回 `{\"url\": \"/attachments/<id>\"}`。文件同样写入附件表与内容寻址存储。"""
    if file is None or not file.filename:
        raise ApiError.bad_request("请粘贴图片文件")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if (
        file.content_type or ""
    ) not in attachments.IMAGE_TYPES and suffix not in ALLOWED_EXTENSIONS:
        raise ApiError.bad_request("只支持粘贴图片")
    payload = await file.read(MAX_IMAGE_BYTES + 1)
    if len(payload) > MAX_IMAGE_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    if not payload:
        raise ApiError.bad_request("请粘贴图片文件")
    row = await attachments.save(session, owner, store, file.filename, file.content_type, payload)
    return {"url": attachments.url_of(row)}
