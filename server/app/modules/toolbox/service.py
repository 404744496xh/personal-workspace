"""工具箱服务端能力：调用 Windows 自带 OCR 识别截图文字，不落盘、不联网。"""

import asyncio
import base64
import binascii
import json
import logging
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.core.errors import ApiError
from app.shared.executables import find_executable

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_BASE64_CHARS = 24_000_000
OCR_TIMEOUT_SECONDS = 30
SCRIPT_PATH = Path(__file__).with_name("win_ocr.ps1")
DATA_URL_PATTERN = re.compile(
    r"^data:image/[a-zA-Z0-9.+-]+;base64,(?P<data>.+)$", re.DOTALL
)
IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
    (b"BM", ".bmp"),
)
FULLWIDTH_PUNCTUATION = set("，。、；：？！（）【】《》“”‘’…—·．～")


def image_suffix(payload: bytes) -> str | None:
    for signature, suffix in IMAGE_SIGNATURES:
        if payload.startswith(signature):
            return suffix
    return None


def decode_image_data(raw: str) -> tuple[bytes, str]:
    """解析 data URL 或纯 Base64，按文件签名确认是支持的图片类型。"""
    value = (raw or "").strip()
    if not value:
        raise ApiError.bad_request("请提供要识别的截图")
    if value.startswith("data:"):
        match = DATA_URL_PATTERN.match(value)
        if not match:
            raise ApiError.bad_request("图片数据格式不正确，请使用 data:image/...;base64 或纯 Base64")
        value = match.group("data")
    value = re.sub(r"\s+", "", value)
    if len(value) > MAX_BASE64_CHARS:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "图片过大，请压缩或裁剪后重试")
    try:
        payload = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ApiError.bad_request("图片数据不是有效的 Base64") from error
    if not payload:
        raise ApiError.bad_request("请提供要识别的截图")
    if len(payload) > MAX_IMAGE_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "图片过大，请压缩或裁剪后重试")
    suffix = image_suffix(payload)
    if suffix is None:
        raise ApiError.bad_request("仅支持 PNG / JPEG / BMP / GIF 图片")
    return payload, suffix


def powershell_executable() -> str:
    """Windows PowerShell 5.1 才支持直接调用 WinRT OCR；非 Windows 明确返回不可用。"""
    if sys.platform != "win32":
        raise ApiError(503, "OCR_UNAVAILABLE", "截图 OCR 目前仅支持在 Windows 本机上运行")
    system_root = os.environ.get("SystemRoot") or r"C:\Windows"
    candidate = (
        Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    )
    configured = os.environ.get("OCR_POWERSHELL", "")
    found = find_executable("powershell", configured, candidates=[candidate])
    if not found:
        raise ApiError(503, "OCR_UNAVAILABLE", "未找到 Windows PowerShell，无法调用本机 OCR")
    return found


def _needs_space(
    previous: dict[str, Any],
    previous_text: str,
    current: dict[str, Any],
    current_text: str,
) -> bool:
    """OCR 按词返回，用相邻词框的间距判断原本是否有空格。"""
    if previous_text[-1] in FULLWIDTH_PUNCTUATION or current_text[0] in FULLWIDTH_PUNCTUATION:
        return False
    try:
        prev_x = float(previous.get("x", 0) or 0)
        prev_width = float(previous.get("w", 0) or 0)
        prev_height = float(previous.get("h", 0) or 0)
        cur_x = float(current.get("x", 0) or 0)
        cur_height = float(current.get("h", 0) or 0)
    except (TypeError, ValueError):
        return True
    gap = cur_x - (prev_x + prev_width)
    height = min(prev_height, cur_height) if prev_height and cur_height else max(
        prev_height, cur_height
    )
    return gap > max(2.0, height * 0.3)


def join_ocr_words(words: list[dict[str, Any]]) -> str:
    ordered = sorted(
        (word for word in words if str(word.get("t", "")).strip()),
        key=lambda word: float(word.get("x", 0) or 0),
    )
    parts: list[str] = []
    previous: dict[str, Any] | None = None
    previous_text = ""
    for word in ordered:
        text = str(word.get("t", ""))
        if previous is not None and _needs_space(previous, previous_text, word, text):
            parts.append(" ")
        parts.append(text)
        previous = word
        previous_text = text
    line = "".join(parts).strip()
    line = re.sub(r"\s+([，。、；：？！）》】”’])", r"\1", line)
    line = re.sub(r"([（《【“‘])\s+", r"\1", line)
    return line


def join_ocr_lines(lines: list[dict[str, Any]]) -> str:
    rows: list[tuple[float, float, str]] = []
    for line in lines:
        raw_words = line.get("words")
        if not isinstance(raw_words, list):
            continue
        words = [word for word in raw_words if isinstance(word, dict)]
        text = join_ocr_words(words)
        if not text:
            continue
        try:
            top = min(float(word.get("y", 0) or 0) for word in words)
            left = min(float(word.get("x", 0) or 0) for word in words)
        except (TypeError, ValueError):
            top, left = 0.0, 0.0
        rows.append((top, left, text))
    rows.sort(key=lambda row: (row[0], row[1]))
    return "\n".join(row[2] for row in rows)


async def _run_ocr_script(image_path: Path, executable: str) -> list[dict[str, Any]]:
    if not SCRIPT_PATH.is_file():
        raise ApiError(503, "OCR_UNAVAILABLE", "缺少本机 OCR 脚本文件")
    command = [
        executable,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(SCRIPT_PATH),
        "-Path",
        str(image_path),
    ]
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        logger.warning("OCR process start failed: %s", error)
        raise ApiError(503, "OCR_UNAVAILABLE", "无法启动本机 OCR 引擎") from error
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=OCR_TIMEOUT_SECONDS
        )
    except TimeoutError as error:
        process.kill()
        await process.wait()
        raise ApiError(504, "OCR_TIMEOUT", "本机 OCR 识别超时，请重试") from error
    if b"NO_OCR_ENGINE" in stderr:
        raise ApiError(
            503,
            "OCR_UNAVAILABLE",
            "本机未安装可用的 OCR 语言，请在 Windows 设置中安装中文语言包",
        )
    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip()
        logger.warning("OCR script failed (%s): %s", process.returncode, detail[:500])
        raise ApiError(502, "OCR_ERROR", "本机 OCR 识别失败，请重试")
    raw = stdout.decode("utf-8", errors="replace").strip().lstrip("\ufeff")
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except ValueError as error:
        logger.warning("OCR script output is not JSON: %s", raw[:500])
        raise ApiError(502, "OCR_ERROR", "本机 OCR 返回格式不正确，请重试") from error
    if isinstance(parsed, dict):
        parsed = [parsed]
    if not isinstance(parsed, list):
        raise ApiError(502, "OCR_ERROR", "本机 OCR 返回格式不正确，请重试")
    return [item for item in parsed if isinstance(item, dict)]


async def recognize_screenshot(image_base64: str) -> str:
    payload, suffix = decode_image_data(image_base64)
    executable = powershell_executable()
    with tempfile.NamedTemporaryFile(
        prefix="workspace-ocr-", suffix=suffix, delete=False
    ) as handle:
        handle.write(payload)
        temp_path = Path(handle.name)
    try:
        lines = await _run_ocr_script(temp_path, executable)
    finally:
        temp_path.unlink(missing_ok=True)
    return join_ocr_lines(lines)
