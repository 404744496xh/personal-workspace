"""按用户读写设置，并给定时任务提供自动报告配置。"""

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.models.settings import WorkspaceSettings as SettingsRow
from app.schemas.settings import (
    DEFAULT_COLLAPSE,
    DEFAULT_QUICK_TODO,
    DEFAULT_SEARCH,
    DEFAULT_TIME,
    WorkspaceSettingsRequest,
    WorkspaceSettingsView,
    defaults,
)
from app.services.report_defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)

TIME_PATTERN = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def _shortcut(raw: str | None, fallback: str) -> str:
    value = (raw or "").strip()
    if not value:
        return fallback
    if len(value) > 32:
        raise ApiError.bad_request("快捷键不能超过 32 个字符")
    return value


def _text(raw: str | None, limit: int) -> str:
    value = (raw or "").strip()
    if len(value) > limit:
        raise ApiError.bad_request(f"设置项过长，最多 {limit} 个字符")
    return value


def _int_value(raw: int | None, fallback: int, minimum: int, maximum: int) -> int:
    if raw is None or raw < minimum or raw > maximum:
        return fallback
    return raw


def _time(raw: str | None) -> str:
    value = (raw or "").strip()
    return value if TIME_PATTERN.fullmatch(value) else DEFAULT_TIME


def _blank_to(raw: str | None, fallback: str) -> str:
    value = (raw or "").strip()
    return value or fallback


def normalize(payload: WorkspaceSettingsRequest) -> WorkspaceSettingsView:
    return WorkspaceSettingsView(
        collapse_shortcut=_shortcut(payload.collapse_shortcut, DEFAULT_COLLAPSE),
        quick_todo_shortcut=_shortcut(payload.quick_todo_shortcut, DEFAULT_QUICK_TODO),
        search_shortcut=_shortcut(payload.search_shortcut, DEFAULT_SEARCH),
        ai_base_url=_text(payload.ai_base_url, 500),
        ai_model=_text(payload.ai_model, 100),
        ai_api_key=_text(payload.ai_api_key, 500),
        report_owner_name=_text(payload.report_owner_name, 64),
        report_group_name=_text(payload.report_group_name, 64),
        report_requirements=_blank_to(_text(payload.report_requirements, 20000), REQUIREMENTS),
        week_template=_blank_to(_text(payload.week_template, 20000), WEEK_TEMPLATE),
        month_template=_blank_to(_text(payload.month_template, 20000), MONTH_TEMPLATE),
        year_template=_blank_to(_text(payload.year_template, 20000), YEAR_TEMPLATE),
        auto_weekly_enabled=bool(payload.auto_weekly_enabled),
        auto_weekly_day=_int_value(payload.auto_weekly_day, 5, 1, 7),
        auto_weekly_time=_time(payload.auto_weekly_time),
        auto_weekly_todo=_text(payload.auto_weekly_todo, 64),
        auto_monthly_enabled=bool(payload.auto_monthly_enabled),
        auto_monthly_day=_int_value(payload.auto_monthly_day, 0, 0, 31),
        auto_monthly_time=_time(payload.auto_monthly_time),
        auto_monthly_todo=_text(payload.auto_monthly_todo, 64),
        auto_yearly_enabled=bool(payload.auto_yearly_enabled),
        auto_yearly_month=_int_value(payload.auto_yearly_month, 12, 1, 12),
        auto_yearly_day=_int_value(payload.auto_yearly_day, 31, 1, 31),
        auto_yearly_time=_time(payload.auto_yearly_time),
        auto_yearly_todo=_text(payload.auto_yearly_todo, 64),
    )


def _from_row(row: SettingsRow | None) -> WorkspaceSettingsView:
    if row is None or not isinstance(row.data, dict) or not row.data:
        return defaults()
    return normalize(WorkspaceSettingsRequest(**row.data))


async def load_row(session: AsyncSession, owner: str) -> dict | None:
    row = await session.scalar(
        select(SettingsRow).where(SettingsRow.owner == owner)
    )
    return None if row is None or not isinstance(row.data, dict) else row.data


async def get_settings(session: AsyncSession, owner: str) -> WorkspaceSettingsView:
    row = await session.scalar(select(SettingsRow).where(SettingsRow.owner == owner))
    return _from_row(row)


async def save_settings(
    session: AsyncSession, owner: str, payload: WorkspaceSettingsRequest
) -> WorkspaceSettingsView:
    view = normalize(payload)
    row = await session.scalar(select(SettingsRow).where(SettingsRow.owner == owner))
    stored = view.model_dump()
    if row is None:
        session.add(SettingsRow(owner=owner, data=stored))
    else:
        row.data = stored
    await session.commit()
    return view


async def auto_settings(session: AsyncSession) -> list[dict]:
    """定时任务扫描：返回所有启用了自动报告的用户配置。"""
    rows = (await session.scalars(select(SettingsRow))).all()
    result: list[dict] = []
    for row in rows:
        view = _from_row(row)
        if not (
            view.auto_weekly_enabled
            or view.auto_monthly_enabled
            or view.auto_yearly_enabled
        ):
            continue
        result.append(
            {
                "owner": row.owner,
                "weekly_enabled": view.auto_weekly_enabled,
                "weekly_day": view.auto_weekly_day,
                "weekly_time": view.auto_weekly_time,
                "monthly_enabled": view.auto_monthly_enabled,
                "monthly_day": view.auto_monthly_day,
                "monthly_time": view.auto_monthly_time,
                "yearly_enabled": view.auto_yearly_enabled,
                "yearly_month": view.auto_yearly_month,
                "yearly_day": view.auto_yearly_day,
                "yearly_time": view.auto_yearly_time,
            }
        )
    return result
