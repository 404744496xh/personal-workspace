from fastapi import APIRouter, Depends

from app.core.deps import current_owner
from app.modules.toolbox import service
from app.modules.toolbox.schemas import OcrRequest, OcrResult

router = APIRouter(prefix="/toolbox", tags=["toolbox"])


@router.post("/ocr", response_model=OcrResult, summary="识别截图中的文字（本机 OCR）")
async def recognize_ocr(
    payload: OcrRequest,
    _: str = Depends(current_owner),
) -> OcrResult:
    """接收 Base64 截图，在服务所在 Windows 本机调用 Windows OCR 识别中英文文字。`imageBase64` 可带 data URL 前缀，支持 PNG / JPEG / BMP / GIF，解码后最大 15MB；返回按原图换行拼接的纯文本。不保存图片、不调用外部服务。"""
    text = await service.recognize_screenshot(payload.image_base64)
    return OcrResult(text=text)
