"""按用户读写设置，并给定时任务提供自动报告配置。"""

import re
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ai import AiClient
from app.core.config import Settings
from app.core.config import get_settings as get_app_settings
from app.core.errors import ApiError
from app.modules.reports.defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)
from app.modules.settings.models import WorkspaceSettings as SettingsRow
from app.modules.settings.schemas import (
    DEFAULT_BACKUP_KEEP,
    DEFAULT_BACKUP_TIME,
    DEFAULT_COLLAPSE,
    DEFAULT_NEXT_NAV,
    DEFAULT_PREV_NAV,
    DEFAULT_QUICK_TODO,
    DEFAULT_SEARCH,
    DEFAULT_TIME,
    AiModelConfig,
    WorkspaceSettingsRequest,
    WorkspaceSettingsView,
    defaults,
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


def _time(raw: str | None, fallback: str = DEFAULT_TIME) -> str:
    value = (raw or "").strip()
    return value if TIME_PATTERN.fullmatch(value) else fallback


def _blank_to(raw: str | None, fallback: str) -> str:
    value = (raw or "").strip()
    return value or fallback


MAX_AI_MODELS = 10

# 每个 AI 功能可单独指定模型；未指定时跟随当前模型
AI_FEATURES = (
    "report",
    "todo_import",
    "note_edit",
    "note_summary",
    "wiki",
    "api_chat",
)


def _ai_models(raw: list[AiModelConfig]) -> list[AiModelConfig]:
    """去空行、补 id、去重并限制数量；名字为空时用模型名兜底。"""
    if len(raw) > MAX_AI_MODELS:
        raise ApiError.bad_request(f"最多配置 {MAX_AI_MODELS} 个 AI 模型")
    models: list[AiModelConfig] = []
    seen: set[str] = set()
    for item in raw:
        base_url = _text(item.base_url, 500)
        model_name = _text(item.model, 100)
        if not base_url and not model_name:
            continue
        name = _text(item.name, 100) or model_name or f"模型 {len(models) + 1}"
        model_id = _text(item.id, 64)
        if not model_id or model_id in seen:
            model_id = str(uuid4())
        seen.add(model_id)
        models.append(
            AiModelConfig(
                id=model_id,
                name=name,
                base_url=base_url,
                model=model_name,
                api_key=_text(item.api_key, 500),
            )
        )
        if len(models) >= MAX_AI_MODELS:
            break
    return models


def _feature_models(
    raw: dict[str, str] | None, models: list[AiModelConfig]
) -> dict[str, str]:
    """只保留已知功能且模型仍存在的分配；空值等于跟随当前模型。"""
    valid = {item.id for item in models}
    result: dict[str, str] = {}
    for key in AI_FEATURES:
        model_id = _text((raw or {}).get(key), 64)
        if model_id and model_id in valid:
            result[key] = model_id
    return result


def current_ai_model(
    settings: WorkspaceSettingsView, model_id: str | None = None
) -> AiModelConfig | None:
    """按 id 取模型；显式指定但不存在时返回 None，未指定时取当前模型。"""
    models = list(settings.ai_models or [])
    if model_id:
        return next((item for item in models if item.id == model_id), None)
    return next(
        (item for item in models if item.id == settings.current_model_id),
        models[0] if models else None,
    )


def feature_ai_model(
    settings: WorkspaceSettingsView, feature: str
) -> AiModelConfig | None:
    """取功能指定的模型；未配置或模型已删除时返回 None。"""
    model_id = (settings.ai_feature_models or {}).get(feature) or ""
    if not model_id:
        return None
    return current_ai_model(settings, model_id)


def ai_client_for(
    settings: WorkspaceSettingsView,
    feature: str,
    env: Settings | None = None,
) -> AiClient:
    """功能指定模型优先；未指定或已失效时沿用当前模型（含环境变量回落）。"""
    current = env or get_app_settings()
    model = feature_ai_model(settings, feature)
    if model is not None:
        return AiClient.from_model(model, current)
    return AiClient.from_settings_row(settings.model_dump(), current)


def normalize(payload: WorkspaceSettingsRequest) -> WorkspaceSettingsView:
    legacy_base = _text(payload.ai_base_url, 500)
    legacy_model = _text(payload.ai_model, 100)
    legacy_key = _text(payload.ai_api_key, 500)
    if payload.ai_models is None:
        # 旧客户端只传三个旧字段；有值就合成一条稳定 id 的模型
        if legacy_base or legacy_model or legacy_key:
            models = [
                AiModelConfig(
                    id="legacy",
                    name=legacy_model or "默认模型",
                    base_url=legacy_base,
                    model=legacy_model,
                    api_key=legacy_key,
                )
            ]
            current_id = "legacy"
        else:
            models, current_id = [], ""
    else:
        models = _ai_models(payload.ai_models)
        current_id = _text(payload.current_model_id, 64)
        if current_id not in {item.id for item in models}:
            current_id = models[0].id if models else ""
    current = next((item for item in models if item.id == current_id), None)
    # 旧字段始终镜像当前模型，旧代码、环境变量兜底和旧备份都还能读到配置
    return WorkspaceSettingsView(
        collapse_shortcut=_shortcut(payload.collapse_shortcut, DEFAULT_COLLAPSE),
        quick_todo_shortcut=_shortcut(payload.quick_todo_shortcut, DEFAULT_QUICK_TODO),
        search_shortcut=_shortcut(payload.search_shortcut, DEFAULT_SEARCH),
        prev_nav_shortcut=_shortcut(payload.prev_nav_shortcut, DEFAULT_PREV_NAV),
        next_nav_shortcut=_shortcut(payload.next_nav_shortcut, DEFAULT_NEXT_NAV),
        ai_base_url=current.base_url if current else "",
        ai_model=current.model if current else "",
        ai_api_key=current.api_key if current else "",
        ai_models=models,
        current_model_id=current_id,
        ai_feature_models=_feature_models(payload.ai_feature_models, models),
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
        auto_monthly_day=_int_value(payload.auto_monthly_day, 0, -1, 31),
        auto_monthly_time=_time(payload.auto_monthly_time),
        auto_monthly_todo=_text(payload.auto_monthly_todo, 64),
        auto_yearly_enabled=bool(payload.auto_yearly_enabled),
        auto_yearly_month=_int_value(payload.auto_yearly_month, 12, 1, 12),
        auto_yearly_day=_int_value(payload.auto_yearly_day, 31, 1, 31),
        auto_yearly_time=_time(payload.auto_yearly_time),
        auto_yearly_todo=_text(payload.auto_yearly_todo, 64),
        auto_backup_enabled=bool(payload.auto_backup_enabled),
        auto_backup_time=_time(payload.auto_backup_time, DEFAULT_BACKUP_TIME),
        auto_backup_keep=_int_value(payload.auto_backup_keep, DEFAULT_BACKUP_KEEP, 1, 50),
    )


def _from_row(row: SettingsRow | None) -> WorkspaceSettingsView:
    if row is None or not isinstance(row.data, dict) or not row.data:
        return defaults()
    try:
        return normalize(WorkspaceSettingsRequest(**row.data))
    except Exception:  # noqa: BLE001 - 旧数据或脏数据不应让页面打不开
        return defaults()


async def load_row(session: AsyncSession, owner: str) -> dict | None:
    row = await session.scalar(
        select(SettingsRow).where(SettingsRow.owner == owner)
    )
    return None if row is None or not isinstance(row.data, dict) else row.data


async def get_settings(session: AsyncSession, owner: str) -> WorkspaceSettingsView:
    row = await session.scalar(select(SettingsRow).where(SettingsRow.owner == owner))
    return _from_row(row)


TEXT_FIELDS = (
    "report_requirements",
    "week_template",
    "month_template",
    "year_template",
)


def _stored(payload: WorkspaceSettingsRequest) -> WorkspaceSettingsView:
    """落库版本：报告要求和模板允许存空串，读取时再回落到默认文本。"""
    view = normalize(payload)
    return view.model_copy(
        update={
            field: _text(getattr(payload, field), 20000)
            for field in TEXT_FIELDS
        }
    )


async def save_settings(
    session: AsyncSession, owner: str, payload: WorkspaceSettingsRequest
) -> WorkspaceSettingsView:
    view = _stored(payload)
    row = await session.scalar(select(SettingsRow).where(SettingsRow.owner == owner))
    stored = view.model_dump()
    if row is None:
        session.add(SettingsRow(owner=owner, data=stored))
    else:
        row.data = stored
    await session.commit()
    return view


async def auto_backup_settings(session: AsyncSession) -> list[dict]:
    """定时任务扫描：返回所有启用了自动备份的用户配置。"""
    rows = (await session.scalars(select(SettingsRow))).all()
    result: list[dict] = []
    for row in rows:
        view = _from_row(row)
        if not view.auto_backup_enabled:
            continue
        result.append(
            {
                "owner": row.owner,
                "time": view.auto_backup_time,
                "keep": view.auto_backup_keep,
            }
        )
    return result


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
