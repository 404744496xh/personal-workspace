from pydantic import ConfigDict, Field

from app.core.schemas import ApiModel


class AttachmentView(ApiModel):
    id: str = Field(description="附件唯一标识")
    url: str = Field(description="访问地址，不带 API 前缀：/attachments/{id}")
    filename: str = Field(description="原始文件名")
    content_type: str = Field(description="MIME 类型")
    size: int = Field(description="文件大小（字节）")
    sha256: str = Field(description="文件内容 SHA-256（十六进制）")
    # ready | truncated | pending | unsupported | empty
    text_status: str = Field(
        description="文本抽取状态：ready 已抽取 / truncated 超长截断 / pending 待抽取 / unsupported 不支持 / empty 空文件"
    )
    created_at: str = Field(description="上传时间（ISO 8601）")


class AttachmentTextView(ApiModel):
    id: str = Field(description="附件唯一标识")
    text_status: str = Field(description="文本抽取状态：ready / truncated / pending / unsupported / empty")
    text: str = Field(description="已抽取文本（未抽取或不可抽取时为空字符串）")


class PresignRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "filename": "design.pdf",
                "contentType": "application/pdf",
                "size": 102400,
                "sha256": "0" * 64,
            }
        }
    )

    filename: str = Field(min_length=1, max_length=255, description="文件名，最长 255")
    content_type: str | None = Field(default=None, max_length=128, description="文件 MIME 类型（可选）")
    size: int = Field(ge=1, le=32 * 1024 * 1024, description="文件大小（字节），1–32MB")
    sha256: str = Field(min_length=64, max_length=64, description="文件内容 SHA-256，64 位十六进制")


class PresignResponse(ApiModel):
    # existing：同内容已存在；direct：PUT 到 upload_url 后调 complete；proxy：走 POST /attachments
    mode: str = Field(
        description="上传模式：existing 同内容已存在 / direct PUT 到 uploadUrl 后调 complete / proxy 改走 POST /attachments"
    )
    url: str | None = Field(default=None, description="mode=existing 时已有附件的访问地址")
    upload_url: str | None = Field(default=None, description="mode=direct 时的预签名 PUT 地址")
    method: str = Field(default="PUT", description="预签名上传使用的 HTTP 方法，固定 PUT")
    headers: dict[str, str] = Field(default_factory=dict, description="预签名上传需附加的请求头（如 Content-Type）")
    token: str | None = Field(default=None, description="mode=direct 时的完成令牌，传给 POST /attachments/complete")
    expires_in: int = Field(default=900, description="预签名地址与令牌有效期（秒）")
    attachment: AttachmentView | None = Field(default=None, description="mode=existing 时已存在的附件信息")


class CompleteUploadRequest(ApiModel):
    token: str = Field(min_length=1, max_length=8192, description="presign 返回的 HMAC 完成令牌")
