"""预签名上传完成令牌：HMAC 签名，服务端无状态校验。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from app.core.config import Settings
from app.core.errors import ApiError

DEFAULT_TTL = 900


def _secret(settings: Settings) -> bytes:
    value = settings.upload_signing_key or settings.workspace_token or "local-upload-signing-key"
    return value.encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def sign_upload(settings: Settings, payload: dict, ttl: int = DEFAULT_TTL) -> str:
    body = {**payload, "exp": int(time.time()) + ttl}
    raw = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    encoded = _b64(raw)
    signature = hmac.new(_secret(settings), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64(signature)}"


def verify_upload(settings: Settings, token: str) -> dict:
    try:
        encoded, signature = (token or "").split(".", 1)
        expected = hmac.new(_secret(settings), encoded.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64(expected), signature):
            raise ValueError("signature")
        payload = json.loads(_unb64(encoded).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("payload")
        if int(payload.get("exp") or 0) < int(time.time()):
            raise ValueError("expired")
        return payload
    except (ValueError, TypeError, json.JSONDecodeError) as error:
        raise ApiError(400, "UPLOAD_TOKEN_INVALID", "上传令牌无效或已过期") from error
