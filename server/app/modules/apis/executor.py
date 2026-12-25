"""后端代理发送 HTTP 请求：绕开浏览器 CORS，限制超时与响应体大小。"""

import base64
import binascii
import re
from time import perf_counter
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx

from app.core.errors import ApiError
from app.modules.apis.schemas import (
    ApiResponseHeader,
    ApiSendRequest,
    ApiSendResponse,
)

TIMEOUT_SECONDS = 30.0
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
BINARY_MIME_PREFIXES = (
    "image/",
    "audio/",
    "video/",
    "font/",
    "application/pdf",
    "application/zip",
    "application/gzip",
    "application/x-gzip",
    "application/x-tar",
    "application/x-7z-compressed",
    "application/x-rar-compressed",
    "application/vnd.rar",
    "application/octet-stream",
    "application/vnd.",
    "application/msword",
    "application/ms-excel",
    "application/x-excel",
    "application/x-xls",
    "application/java-archive",
    "application/epub+zip",
    "application/wasm",
    "application/x-shockwave-flash",
    "application/x-msdownload",
)
TEXT_CONTROL_CHARS = {"\b", "\t", "\n", "\f", "\r"}


PATH_PARAM_PATTERN = re.compile(r"(?<!\{)\{\s*([^{}\s/]+)\s*\}(?!\})")


def _enabled_items(items) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for item in items:
        key = item.key.strip()
        if item.enabled and key:
            pairs.append((key, item.value))
    return pairs


def _split_params(params) -> tuple[dict[str, str], list[tuple[str, str]]]:
    path_values: dict[str, str] = {}
    query: list[tuple[str, str]] = []
    for item in params:
        key = item.key.strip()
        if not item.enabled or not key:
            continue
        if str(getattr(item, "location", "") or "").strip().lower() == "path":
            path_values[key] = item.value
        else:
            query.append((key, item.value))
    return path_values, query


def _substitute_path_params(url: str, values: dict[str, str]) -> str:
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        value = values.get(name, "")
        if not value.strip():
            missing.append(name)
            return match.group(0)
        return quote(value, safe="")

    replaced = PATH_PARAM_PATTERN.sub(replace, url)
    if missing:
        names = "、".join(dict.fromkeys(missing))
        raise ApiError.bad_request(f"缺少路径参数：{names}")
    return replaced


def build_url(raw_url: str, params) -> str:
    url = raw_url.strip()
    if not url:
        raise ApiError.bad_request("请输入请求 URL")
    try:
        parts = urlsplit(url)
        _ = parts.port
    except ValueError as error:
        raise ApiError.bad_request("URL 格式不正确") from error
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ApiError.bad_request("URL 需以 http:// 或 https:// 开头")
    path_values, extra = _split_params(params)
    parts = parts._replace(path=_substitute_path_params(parts.path, path_values))
    if extra:
        existing = parse_qsl(parts.query, keep_blank_values=True)
        parts = parts._replace(query=urlencode([*existing, *extra]))
    return urlunsplit(parts)


def build_headers(items, body_type: str, body: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in _enabled_items(items):
        headers[key] = value
    has_content_type = any(key.lower() == "content-type" for key in headers)
    if body and not has_content_type:
        if body_type == "json":
            headers["Content-Type"] = "application/json"
        elif body_type == "text":
            headers["Content-Type"] = "text/plain; charset=utf-8"
    return headers


def _is_text_body(content_type: str, raw: bytes) -> bool:
    mime = content_type.split(";")[0].strip().lower()
    if mime.startswith("text/") or mime == "image/svg+xml":
        return True
    if mime in {
        "application/json",
        "application/xml",
        "application/javascript",
        "application/x-javascript",
        "application/x-www-form-urlencoded",
        "application/yaml",
        "application/x-yaml",
        "application/csv",
    }:
        return True
    if mime.endswith(("+json", "+xml")):
        return True
    if mime.startswith(BINARY_MIME_PREFIXES):
        return False
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    # 二进制格式偶尔也能拼成合法 UTF-8，出现 NUL 等控制字符时仍按二进制处理
    return not any(ord(char) < 32 and char not in TEXT_CONTROL_CHARS for char in text)


def _multipart_parts(payload: ApiSendRequest):
    parts: list[tuple[str, object]] = []
    for item in payload.form_data:
        key = item.key.strip()
        if item.enabled and key:
            parts.append((key, (None, item.value)))
    for upload in payload.files:
        key = upload.key.strip()
        if not key:
            continue
        try:
            raw = base64.b64decode(upload.data_base64 or "", validate=True)
        except (ValueError, binascii.Error) as error:
            raise ApiError.bad_request(
                f"文件 {upload.filename} 内容不是合法 base64"
            ) from error
        parts.append(
            (
                key,
                (
                    upload.filename or "file",
                    raw,
                    upload.content_type or "application/octet-stream",
                ),
            )
        )
    return parts


async def execute_request(payload: ApiSendRequest) -> ApiSendResponse:
    url = build_url(payload.url, payload.params)
    headers = build_headers(payload.headers, payload.body_type, payload.body)
    request_kwargs: dict[str, object] = {"headers": headers}
    if payload.body_type == "form-data":
        headers = {
            key: value for key, value in headers.items() if key.lower() != "content-type"
        }
        request_kwargs["headers"] = headers
        request_kwargs["files"] = _multipart_parts(payload)
    else:
        body = payload.body if payload.body_type in ("json", "text") else ""
        request_kwargs["content"] = (
            body.encode("utf-8") if body and payload.method != "HEAD" else None
        )
    started = perf_counter()
    timeout = httpx.Timeout(TIMEOUT_SECONDS, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            async with client.stream(
                payload.method, url, **request_kwargs
            ) as response:
                chunks: list[bytes] = []
                received = 0
                truncated = False
                async for chunk in response.aiter_bytes():
                    if not chunk:
                        continue
                    remaining = MAX_RESPONSE_BYTES - received
                    if len(chunk) > remaining:
                        if remaining > 0:
                            chunks.append(chunk[:remaining])
                        received = MAX_RESPONSE_BYTES
                        truncated = True
                        break
                    chunks.append(chunk)
                    received += len(chunk)
                duration_ms = max(0, round((perf_counter() - started) * 1000))
                raw = b"".join(chunks)
                content_type = response.headers.get("content-type", "")
                if _is_text_body(content_type, raw):
                    encoding = response.encoding or "utf-8"
                    try:
                        text = raw.decode(encoding, errors="replace")
                    except LookupError:
                        text = raw.decode("utf-8", errors="replace")
                    body_base64 = None
                else:
                    text = ""
                    body_base64 = base64.b64encode(raw).decode("ascii")
                return ApiSendResponse(
                    status_code=response.status_code,
                    status_text=response.reason_phrase or "",
                    headers=[
                        ApiResponseHeader(key=key, value=value)
                        for key, value in response.headers.multi_items()
                    ],
                    body=text,
                    body_base64=body_base64,
                    size_bytes=received,
                    duration_ms=duration_ms,
                    truncated=truncated,
                    url=str(response.url),
                )
    except httpx.TimeoutException as error:
        raise ApiError(
            504, "API_TIMEOUT", f"请求超时（{int(TIMEOUT_SECONDS)} 秒）"
        ) from error
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        message = str(error) or error.__class__.__name__
        raise ApiError(502, "API_REQUEST_FAILED", f"请求失败：{message}") from error
