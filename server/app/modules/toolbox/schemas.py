from pydantic import ConfigDict, Field

from app.core.schemas import ApiModel


class OcrRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "imageBase64": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg...",
            }
        }
    )

    image_base64: str = Field(
        max_length=24_000_000,
        description="截图的 Base64 内容，可带 data:image/...;base64, 前缀；支持 PNG / JPEG / BMP / GIF，解码后最大 15MB",
    )


class OcrResult(ApiModel):
    text: str = Field(
        description="识别出的纯文本，按原图换行输出；未识别到文字时为空字符串"
    )
