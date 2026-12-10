from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.api.views import command_view
from app.db import get_session
from app.schemas.command import QuickCommandUpsertRequest, QuickCommandView
from app.services import commands

router = APIRouter(prefix="/commands", tags=["commands"])


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[QuickCommandView])
async def list_commands(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[QuickCommandView]:
    rows = await commands.list_commands(session, owner)
    return [command_view(row) for row in rows]


@router.get("/{name}", response_model=QuickCommandView)
async def get_command(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    return command_view(await commands.get_command(session, owner, name))


@router.post("", response_model=QuickCommandView)
async def create_command(
    payload: QuickCommandUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    return command_view(await commands.create_command(session, owner, payload))


@router.put("/{name}", response_model=QuickCommandView)
async def update_command(
    name: str,
    payload: QuickCommandUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> QuickCommandView:
    return command_view(
        await commands.update_command(session, owner, name, payload)
    )


@router.delete("/{name}", status_code=204)
async def delete_command(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    await commands.delete_command(session, owner, name)
    return None
