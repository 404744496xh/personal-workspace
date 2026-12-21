from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.commands import service as commands
from app.modules.commands.schemas import QuickCommandUpsertRequest, QuickCommandView
from app.modules.commands.views import command_view

router = APIRouter(prefix="/commands", tags=["commands"])


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[QuickCommandView], summary="查询快捷命令列表")
async def list_commands(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[QuickCommandView]:
    """返回当前用户的全部快捷命令，含标题、命令内容、备注、分类、关联项目与标签。"""
    rows = await commands.list_commands(session, owner)
    return [command_view(row) for row in rows]


@router.get("/{name}", response_model=QuickCommandView, summary="查询快捷命令详情")
async def get_command(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    """按 `name` 获取单条快捷命令；不存在或不属于当前用户返回 404。"""
    return command_view(await commands.get_command(session, owner, name))


@router.post("", response_model=QuickCommandView, summary="创建快捷命令")
async def create_command(
    payload: QuickCommandUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    """`title` 与 `command` 必填（command 最长 5000）；`note` 最长 2000，`category` 最长 32，`tags` 最多 10 个；`project` 非空时必须指向自己的项目，否则返回 404。"""
    return command_view(await commands.create_command(session, owner, payload))


@router.put("/{name}", response_model=QuickCommandView, summary="更新快捷命令")
async def update_command(
    name: str,
    payload: QuickCommandUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    """整体更新（PUT），字段规则同创建。"""
    return command_view(
        await commands.update_command(session, owner, name, payload)
    )


@router.delete("/{name}", status_code=204, summary="删除快捷命令")
async def delete_command(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除指定快捷命令，需要 `?confirm=true`。"""
    await commands.delete_command(session, owner, name)
    return None
