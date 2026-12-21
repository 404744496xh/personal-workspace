import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session, isoformat
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.changes import service as changes_service
from app.modules.changes.schemas import ChangesResponse

router = APIRouter(prefix="/changes", tags=["changes"])


def _int_param(raw: str | None, default: int, name: str, minimum: int, maximum: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as error:
        raise ApiError.bad_request(f"{name} 必须是整数") from error
    if value < minimum or value > maximum:
        raise ApiError.bad_request(f"{name} 超出范围")
    return value


@router.get("", response_model=ChangesResponse, summary="拉取增量变更")
async def list_changes(
    since: str | None = Query(default=None, description="只返回 seq 大于等于该值的变更，默认 0"),
    limit: str | None = Query(default=None, description="最多返回条数，默认 200，范围 1–500"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ChangesResponse:
    """按 `since`（默认 0）与 `limit`（默认 200，范围 1–500）返回当前用户的变更日志（待办 / 项目 / 文档的写入与删除），按 `seq` 升序。返回 `{cursor, oldestSeq, hasMore, changes}`；`deleted=true` 时 `payload` 为 `null`。"""
    since_value = _int_param(since, 0, "since", 0, 2**63 - 1)
    limit_value = _int_param(limit, 200, "limit", 1, 500)
    items, cursor, oldest, has_more = await changes_service.list_changes(
        session, owner, since_value, limit_value
    )
    return ChangesResponse(
        cursor=cursor,
        oldest_seq=oldest,
        has_more=has_more,
        changes=[
            {
                "seq": item.seq,
                "kind": item.type,
                "name": item.name,
                "deleted": item.deleted,
                "updated_at": isoformat(item.changed_at) or "",
                "payload": (
                    None
                    if item.deleted or not item.payload
                    else json.loads(item.payload)
                ),
            }
            for item in items
        ],
    )
