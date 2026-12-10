import json

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.db import get_session, isoformat
from app.schemas.search import ChangesResponse
from app.services import changes as changes_service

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


@router.get("", response_model=ChangesResponse)
async def list_changes(
    since: str | None = None,
    limit: str | None = None,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ChangesResponse:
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
