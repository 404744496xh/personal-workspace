"""保险箱接口模型：请求严格拒绝多余字段，防止明文字段被误传进服务端。"""

import base64
import binascii
import re

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel, to_camel

SUPPORTED_KDF = {"PBKDF2-SHA256"}
MIN_ITERATIONS = 100_000
MAX_ITERATIONS = 5_000_000
MAX_SALT_BYTES = 64
MAX_WRAPPED_KEY_BYTES = 512
MAX_CIPHERTEXT_CHARS = 65_536
ITEM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _decode_base64(value: str, label: str, *, min_bytes: int, max_bytes: int) -> str:
    text = (value or "").strip()
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError(f"{label}不是合法的 base64") from error
    if len(raw) < min_bytes or len(raw) > max_bytes:
        raise ValueError(f"{label}长度不合法")
    return text


class VaultRequestModel(ApiModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        extra="forbid",
    )


class VaultKeyRequest(VaultRequestModel):
    """初始化保险箱或更换主密码时提交的密钥包裹头。"""

    kdf: str = Field(default="PBKDF2-SHA256", description="密钥派生算法，仅支持 PBKDF2-SHA256")
    iterations: int = Field(
        ge=MIN_ITERATIONS, le=MAX_ITERATIONS, description="PBKDF2 迭代次数，范围 100000–5000000"
    )
    salt: str = Field(description="派生盐值，base64 编码（解码后 8–64 字节）")
    wrapped_key: str = Field(description="主密码包裹后的数据密钥，base64 编码（解码后 16–512 字节）")
    key_version: int = Field(default=1, ge=1, le=100, description="密钥版本号，默认 1")

    @field_validator("kdf")
    @classmethod
    def validate_kdf(cls, value: str) -> str:
        if value not in SUPPORTED_KDF:
            raise ValueError("不支持的密钥派生算法")
        return value

    @field_validator("salt")
    @classmethod
    def validate_salt(cls, value: str) -> str:
        return _decode_base64(value, "salt", min_bytes=8, max_bytes=MAX_SALT_BYTES)

    @field_validator("wrapped_key")
    @classmethod
    def validate_wrapped_key(cls, value: str) -> str:
        return _decode_base64(
            value, "wrappedKey", min_bytes=16, max_bytes=MAX_WRAPPED_KEY_BYTES
        )


class VaultItemCreateRequest(VaultRequestModel):
    id: str = Field(description="客户端生成的条目 id（8–64 位字母、数字、下划线或连字符）")
    ciphertext: str = Field(description="客户端 AES-256-GCM 加密后的条目密文，base64 编码")

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        text = (value or "").strip()
        if not ITEM_ID_PATTERN.fullmatch(text):
            raise ValueError("条目 id 格式不正确")
        return text

    @field_validator("ciphertext")
    @classmethod
    def validate_ciphertext(cls, value: str) -> str:
        text = (value or "").strip()
        if len(text) > MAX_CIPHERTEXT_CHARS:
            raise ValueError("条目内容过大")
        return _decode_base64(text, "密文", min_bytes=16, max_bytes=MAX_CIPHERTEXT_CHARS)


class VaultItemUpdateRequest(VaultRequestModel):
    ciphertext: str = Field(description="更新后的条目密文，base64 编码（客户端加密）")
    expected_revision: int = Field(ge=1, description="期望的当前 revision，用于乐观锁并发控制")

    @field_validator("ciphertext")
    @classmethod
    def validate_ciphertext(cls, value: str) -> str:
        text = (value or "").strip()
        if len(text) > MAX_CIPHERTEXT_CHARS:
            raise ValueError("条目内容过大")
        return _decode_base64(text, "密文", min_bytes=16, max_bytes=MAX_CIPHERTEXT_CHARS)


class VaultRestoreRequest(VaultRequestModel):
    vault: VaultKeyRequest = Field(description="备份中的密钥包裹头")
    items: list[VaultItemCreateRequest] = Field(description="备份中的保险箱条目列表")


class VaultHeaderView(ApiModel):
    kdf: str = Field(description="密钥派生算法")
    iterations: int = Field(description="PBKDF2 迭代次数")
    salt: str = Field(description="派生盐值（base64）")
    wrapped_key: str = Field(description="被主密码包裹的数据密钥（base64）")
    key_version: int = Field(description="密钥版本号")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class VaultItemView(ApiModel):
    id: str = Field(description="条目 id")
    ciphertext: str = Field(description="条目密文（base64，客户端加密）")
    revision: int = Field(description="条目版本号（每次更新递增，用于乐观锁）")
    created_at: str = Field(description="创建时间（ISO 8601）")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class VaultView(ApiModel):
    initialized: bool = Field(description="是否已初始化保险箱")
    vault: VaultHeaderView | None = Field(default=None, description="密钥包裹头；未初始化时为 null")
    items: list[VaultItemView] = Field(description="条目列表（仅密文）")
