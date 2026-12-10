from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.api.views import todo_view
from app.db import get_session
from app.schemas.todo import TodoListResponse, TodoUpsertRequest, TodoView
from app.services import todos as service

router = APIRouter(prefix="/todos", tags=["todos"])

STATUS_VALUES = {"ALL", "OPEN", "DONE", "DISMISSED"}
PRIORITY_VALUES = {"HIGH", "MEDIUM", "LOW"}


@router.get("", response_model=TodoListResponse)
async def list_todos(
    q: str = "",
    status: str = "all",
    priority: str = "",
    page: int = Query(default=1, ge=1, le=10_000),
    size: int = Query(default=20, ge=1, le=500),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> TodoListResponse:
    keyword = q.strip()
    if len(keyword) > 100:
        raise ApiError.bad_request("搜索关键词不能超过 100 个字符")
    normalized_status = status.strip().upper()
    if normalized_status not in STATUS_VALUES:
        raise ApiError.bad_request("status 参数不合法")
    normalized_priority = priority.strip().upper()
    if normalized_priority and normalized_priority not in PRIORITY_VALUES:
        raise ApiError.bad_request("priority 参数不合法")

    items, total = await service.list_todos(
        session, owner, keyword, normalized_status, normalized_priority, page, size
    )
    return TodoListResponse(
        items=[todo_view(item) for item in items], total=total, page=page, size=size
    )


@router.get("/{name}", response_model=TodoView)
async def get_todo(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> TodoView:
    return todo_view(await service.get_todo(session, owner, name))


@router.post("", response_model=TodoView)
async def create_todo(
    payload: TodoUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> TodoView:
    return todo_view(await service.create_todo(session, owner, payload))


@router.put("/{name}", response_model=TodoView)
async def update_todo(
    name: str,
    payload: TodoUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> TodoView:
    return todo_view(await service.update_todo(session, owner, name, payload))


@router.delete("/{name}", status_code=204)
async def delete_todo(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.delete_todo(session, owner, name)
    return Response(status_code=204)
