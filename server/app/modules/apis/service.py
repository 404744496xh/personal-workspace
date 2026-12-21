"""API 调试请求读写：与项目关联、参数 / Header / Body / 认证 / 分组持久化与发送历史。"""

from uuid import uuid4

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import ApiError
from app.modules.apis.models import ApiCallHistory, ApiRequest
from app.modules.apis.schemas import (
    ApiHistorySnapshot,
    ApiRequestPayload,
    ApiSendRequest,
    ApiSendResponse,
    KeyValueItem,
)
from app.modules.projects.models import Project

MAX_ITEMS = 50
MAX_HISTORY = 100


def normalize_items(items: list[KeyValueItem] | None) -> list[dict]:
    result: list[dict] = []
    for item in items or []:
        key = item.key.strip()
        value = item.value
        if not key and not value:
            continue
        entry = {
            "key": key,
            "value": value,
            "enabled": bool(item.enabled),
            "description": str(getattr(item, "description", "") or "").strip()[:4000],
        }
        if str(getattr(item, "location", "") or "").strip().lower() == "path":
            entry["location"] = "path"
        result.append(entry)
        if len(result) >= MAX_ITEMS:
            break
    return result


def normalize_form_fields(items) -> list[dict]:
    result: list[dict] = []
    for item in items or []:
        data = item.model_dump(by_alias=True) if hasattr(item, "model_dump") else dict(item)
        key = str(data.get("key") or "").strip()
        value = str(data.get("value") or "")
        kind = data.get("kind") if data.get("kind") in ("text", "file") else "text"
        if not key and not value:
            continue
        result.append(
            {
                "key": key,
                "value": value,
                "enabled": bool(data.get("enabled", True)),
                "kind": kind,
                "description": str(data.get("description") or "").strip()[:4000],
            }
        )
        if len(result) >= MAX_ITEMS:
            break
    return result


def _keep_descriptions(items: list[dict], previous) -> list[dict]:
    """MCP 或旧客户端整体替换列表时没带说明，按 key 保留 Swagger 导入的说明。"""
    by_key: dict[str, str] = {}
    for item in previous or []:
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
            description = str(item.get("description") or "").strip()
            if key and description and key not in by_key:
                by_key[key] = description
    for item in items:
        if item.get("description"):
            continue
        description = by_key.get(str(item.get("key") or "").strip())
        if description:
            item["description"] = description
    return items


def normalize_auth(auth) -> dict:
    if auth is None:
        return {"type": "none"}
    data = auth.model_dump(by_alias=True) if hasattr(auth, "model_dump") else dict(auth)
    return {
        "type": data.get("type") or "none",
        "token": str(data.get("token") or ""),
        "username": str(data.get("username") or ""),
        "password": str(data.get("password") or ""),
        "key": str(data.get("key") or ""),
        "value": str(data.get("value") or ""),
        "location": data.get("location") or "header",
    }


async def _resolve_project(
    session: AsyncSession, owner: str, project: str | None
) -> str | None:
    value = (project or "").strip()
    if not value:
        return None
    exists = await session.scalar(
        select(Project.name).where(Project.owner == owner, Project.name == value)
    )
    if not exists:
        raise ApiError.not_found()
    return value


async def list_api_requests(
    session: AsyncSession,
    owner: str,
    keyword: str = "",
    project: str | None = None,
) -> list[ApiRequest]:
    conditions = [ApiRequest.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(
            or_(
                ApiRequest.title.ilike(needle),
                ApiRequest.url.ilike(needle),
                ApiRequest.group_name.ilike(needle),
            )
        )
    if project:
        conditions.append(ApiRequest.project == project)
    result = await session.scalars(
        select(ApiRequest)
        .where(*conditions)
        .order_by(ApiRequest.updated_at.desc(), ApiRequest.name.asc())
    )
    return list(result)


async def get_api_request(session: AsyncSession, owner: str, name: str) -> ApiRequest:
    row = await session.scalar(
        select(ApiRequest).where(ApiRequest.owner == owner, ApiRequest.name == name)
    )
    if row is None:
        raise ApiError.not_found()
    return row


def _apply(row: ApiRequest, payload: ApiRequestPayload, project: str | None) -> None:
    row.title = payload.title
    row.project = project
    row.group_name = payload.group_name if project else None
    row.environment = payload.environment if project else None
    row.method = payload.method
    row.url = payload.url
    row.params = _keep_descriptions(normalize_items(payload.params), row.params)
    row.headers = _keep_descriptions(normalize_items(payload.headers), row.headers)
    row.body_type = payload.body_type
    row.body = payload.body
    row.form_fields = _keep_descriptions(
        normalize_form_fields(payload.form_fields), row.form_fields
    )
    row.auth = normalize_auth(payload.auth)
    if payload.docs is not None:
        row.docs = payload.docs.model_dump()
    row.updated_at = utcnow()


async def create_api_request(
    session: AsyncSession, owner: str, payload: ApiRequestPayload
) -> ApiRequest:
    project = await _resolve_project(session, owner, payload.project)
    row = ApiRequest(
        name=str(uuid4()),
        owner=owner,
        source="MANUAL",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    _apply(row, payload, project)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def update_api_request(
    session: AsyncSession, owner: str, name: str, payload: ApiRequestPayload
) -> ApiRequest:
    row = await get_api_request(session, owner, name)
    project = await _resolve_project(session, owner, payload.project)
    _apply(row, payload, project)
    await session.commit()
    await session.refresh(row)
    return row


async def delete_api_request(session: AsyncSession, owner: str, name: str) -> None:
    row = await get_api_request(session, owner, name)
    await session.delete(row)
    await session.commit()


async def record_history(
    session: AsyncSession,
    owner: str,
    payload: ApiSendRequest,
    result: ApiSendResponse | None,
    error: str | None,
) -> None:
    snapshot = payload.snapshot
    if snapshot is None:
        snapshot = ApiHistorySnapshot(
            title=payload.url[:200],
            method=payload.method,
            url=payload.url,
            params=payload.params,
            headers=payload.headers,
            body_type=payload.body_type,
            body=payload.body,
        )
    row = ApiCallHistory(
        name=str(uuid4()),
        owner=owner,
        project=snapshot.project,
        request_name=snapshot.request_name,
        title=(snapshot.title or payload.url)[:200],
        method=snapshot.method or payload.method,
        url=snapshot.url or payload.url,
        environment=snapshot.environment,
        snapshot=snapshot.model_dump(by_alias=True),
        status_code=result.status_code if result else None,
        status_text=(result.status_text if result else "")[:100],
        duration_ms=result.duration_ms if result else None,
        size_bytes=result.size_bytes if result else None,
        error=error,
        created_at=utcnow(),
    )
    session.add(row)
    await session.commit()
    stale = list(
        await session.scalars(
            select(ApiCallHistory.name)
            .where(ApiCallHistory.owner == owner)
            .order_by(ApiCallHistory.created_at.desc(), ApiCallHistory.name.asc())
            .offset(MAX_HISTORY)
        )
    )
    if stale:
        await session.execute(
            delete(ApiCallHistory).where(
                ApiCallHistory.owner == owner, ApiCallHistory.name.in_(stale)
            )
        )
        await session.commit()


async def list_history(
    session: AsyncSession,
    owner: str,
    keyword: str = "",
    project: str | None = None,
    limit: int = 50,
) -> list[ApiCallHistory]:
    conditions = [ApiCallHistory.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(
            or_(
                ApiCallHistory.title.ilike(needle),
                ApiCallHistory.url.ilike(needle),
                ApiCallHistory.method.ilike(needle),
            )
        )
    if project:
        conditions.append(ApiCallHistory.project == project)
    result = await session.scalars(
        select(ApiCallHistory)
        .where(*conditions)
        .order_by(ApiCallHistory.created_at.desc(), ApiCallHistory.name.asc())
        .limit(max(1, min(limit, 200)))
    )
    return list(result)


async def get_history(session: AsyncSession, owner: str, name: str) -> ApiCallHistory:
    row = await session.scalar(
        select(ApiCallHistory).where(
            ApiCallHistory.owner == owner, ApiCallHistory.name == name
        )
    )
    if row is None:
        raise ApiError.not_found()
    return row


async def delete_history(session: AsyncSession, owner: str, name: str) -> None:
    row = await get_history(session, owner, name)
    await session.delete(row)
    await session.commit()


async def clear_history(session: AsyncSession, owner: str) -> None:
    await session.execute(delete(ApiCallHistory).where(ApiCallHistory.owner == owner))
    await session.commit()
