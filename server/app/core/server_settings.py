"""服务级设置：存在 data_dir/server-settings.json，覆盖环境变量默认值。

目前只有注册开关；环境变量 WORKSPACE_REGISTRATION 作为未写入文件时的默认值。
"""

import json
import logging
from pathlib import Path

from app.core.config import Settings

logger = logging.getLogger(__name__)

FILE = "server-settings.json"


def _path(data_dir: str) -> Path:
    return Path(data_dir) / FILE


def _read(data_dir: str) -> dict:
    path = _path(data_dir)
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as error:
        logger.warning("服务设置读取失败：%s", error)
    return {}


def _write(data_dir: str, data: dict) -> None:
    path = _path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as error:
        logger.warning("服务设置写入失败：%s", error)
        raise


def registration_enabled(settings: Settings) -> bool:
    data = _read(settings.data_dir)
    value = data.get("registrationEnabled")
    if isinstance(value, bool):
        return value
    return settings.registration_enabled


def set_registration_enabled(data_dir: str, enabled: bool) -> bool:
    data = _read(data_dir)
    data["registrationEnabled"] = bool(enabled)
    _write(data_dir, data)
    return bool(enabled)


def view(settings: Settings) -> dict:
    return {
        "registration_enabled": registration_enabled(settings),
        "env_default": settings.registration_enabled,
    }
