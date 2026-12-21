"""快捷命令读写。"""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.modules.commands.models import QuickCommand
from app.modules.commands.schemas import QuickCommandUpsertRequest
from app.modules.projects.models import Project


def normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: list[str] = []
    for tag in tags:
        trimmed = tag.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
        if len(seen) >= 10:
            break
    return seen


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


async def list_commands(session: AsyncSession, owner: str) -> list[QuickCommand]:
    result = await session.scalars(
        select(QuickCommand)
        .where(QuickCommand.owner == owner)
        .order_by(QuickCommand.created_at.desc(), QuickCommand.name.asc())
    )
    return list(result)


async def get_command(session: AsyncSession, owner: str, name: str) -> QuickCommand:
    command = await session.scalar(
        select(QuickCommand).where(QuickCommand.owner == owner, QuickCommand.name == name)
    )
    if command is None:
        raise ApiError.not_found()
    return command


async def create_command(
    session: AsyncSession, owner: str, payload: QuickCommandUpsertRequest
) -> QuickCommand:
    command = QuickCommand(
        name=str(uuid4()),
        owner=owner,
        title=payload.title,
        command=payload.command,
        note=(payload.note or "").strip() or None,
        category=(payload.category or "").strip() or None,
        project=await _resolve_project(session, owner, payload.project),
        tags=normalize_tags(payload.tags),
    )
    session.add(command)
    await session.commit()
    await session.refresh(command)
    return command


async def update_command(
    session: AsyncSession, owner: str, name: str, payload: QuickCommandUpsertRequest
) -> QuickCommand:
    command = await get_command(session, owner, name)
    command.title = payload.title
    command.command = payload.command
    command.note = (payload.note or "").strip() or None
    command.category = (payload.category or "").strip() or None
    command.project = await _resolve_project(session, owner, payload.project)
    command.tags = normalize_tags(payload.tags)
    await session.commit()
    await session.refresh(command)
    return command


async def delete_command(session: AsyncSession, owner: str, name: str) -> None:
    command = await get_command(session, owner, name)
    await session.delete(command)
    await session.commit()
