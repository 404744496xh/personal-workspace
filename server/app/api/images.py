from uuid import uuid4

from fastapi import APIRouter, Depends, File, UploadFile

from app.api.deps import current_owner, get_storage
from app.api.errors import ApiError
from app.services.storage import Storage

router = APIRouter(prefix="/images", tags=["images"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


@router.post("")
async def upload_image(
    file: UploadFile = File(...),
    _: str = Depends(current_owner),
    storage: Storage = Depends(get_storage),
) -> dict[str, str]:
    if file is None or not file.filename:
        raise ApiError.bad_request("请粘贴图片文件")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if not (file.content_type or "").startswith("image/") and suffix not in ALLOWED_EXTENSIONS:
        raise ApiError.bad_request("只支持粘贴图片")
    payload = await file.read(MAX_IMAGE_BYTES + 1)
    if len(payload) > MAX_IMAGE_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    if not payload:
        raise ApiError.bad_request("请粘贴图片文件")
    name = f"{uuid4().hex}{suffix if suffix in ALLOWED_EXTENSIONS else ''}"
    storage.write(f"uploads/{name}", payload)
    return {"url": f"/uploads/{name}"}
