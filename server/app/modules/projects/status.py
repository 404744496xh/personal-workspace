"""项目状态与状态时间线。

规则来自插件：空白状态按 NOT_STARTED，旧 ACCEPTED 一律视为 ARCHIVED，
时间线按时间升序、相邻不能重复。
"""

from datetime import datetime

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.projects.models import Project
from app.modules.projects.schemas import StatusChangeRequest

STATUS_VALUES = {
    "NOT_STARTED",
    "DEV",
    "TEST",
    "RELEASED",
    "MAINTENANCE",
    "ARCHIVED",
}


def normalize_status(value: str | None) -> str:
    if value is None or not value.strip():
        return "NOT_STARTED"
    normalized = value.strip().upper()
    return "ARCHIVED" if normalized == "ACCEPTED" else normalized


def status_of(project: Project) -> str:
    """展示用：空状态回退为 DEV（开发中），旧 ACCEPTED 视为 ARCHIVED。"""
    raw = (project.status or "").strip().upper()
    if not raw:
        return "DEV"
    return "ARCHIVED" if raw == "ACCEPTED" else raw


def _parse_status_date(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as error:
        raise ApiError.bad_request("状态时间线日期格式不正确") from error
    return parsed


def normalize_status_history(changes: list[StatusChangeRequest]) -> list[dict]:
    if not changes:
        raise ApiError.bad_request("状态时间线不能为空")
    history: list[dict] = []
    previous_date: datetime | None = None
    previous_status: str | None = None
    for change in changes:
        normalized = normalize_status(change.status)
        if normalized == previous_status:
            raise ApiError.bad_request("相邻阶段状态不能相同")
        parsed = _parse_status_date(change.started_at)
        if previous_date is not None and parsed.date() < previous_date.date():
            raise ApiError.bad_request("状态时间线日期需按顺序排列")
        history.append({"status": normalized, "startedAt": change.started_at.strip()})
        previous_date = parsed
        previous_status = normalized
    return history


def ensure_status_history(project: Project) -> list[dict]:
    """补全缺失的当前状态，保证时间线最后一项与 status 一致。"""
    history: list[dict] = []
    for change in project.status_history or []:
        if not isinstance(change, dict) or not change.get("status"):
            continue
        history.append(
            {
                "status": normalize_status(change.get("status")),
                "startedAt": change.get("startedAt"),
            }
        )
    current = status_of(project)
    if not history:
        history.append(
            {
                "status": current,
                "startedAt": isoformat(project.created_at) or isoformat(utcnow()),
            }
        )
    elif history[-1]["status"] != current:
        history.append({"status": current, "startedAt": isoformat(utcnow())})
    project.status = current
    return history


def apply_status(project: Project, status: str) -> None:
    history = ensure_status_history(project)
    current = status_of(project)
    next_status = normalize_status(status)
    if current != next_status:
        history.append({"status": next_status, "startedAt": isoformat(utcnow())})
    project.status = next_status
    project.status_history = history
