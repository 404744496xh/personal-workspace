"""项目 Agent 说明：一个项目一份，直接覆盖保存。"""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.db import isoformat, utcnow
from app.models.project import Project
from app.models.project_agents import ProjectAgents


async def _require_project(session: AsyncSession, owner: str, project: str) -> None:
    exists = await session.scalar(
        select(Project.name).where(Project.owner == owner, Project.name == project)
    )
    if not exists:
        raise ApiError.not_found()


async def get_agents(session: AsyncSession, owner: str, project: str) -> dict:
    await _require_project(session, owner, project)
    row = await session.scalar(
        select(ProjectAgents).where(
            ProjectAgents.owner == owner, ProjectAgents.project == project
        )
    )
    if row is None:
        return {"project": project, "content": "", "updated_at": None}
    return {
        "project": project,
        "content": row.content or "",
        "updated_at": isoformat(row.updated_at),
    }


async def save_agents(
    session: AsyncSession, owner: str, project: str, content: str | None
) -> dict:
    await _require_project(session, owner, project)
    row = await session.scalar(
        select(ProjectAgents).where(
            ProjectAgents.owner == owner, ProjectAgents.project == project
        )
    )
    text = content or ""
    if row is None:
        row = ProjectAgents(
            name=str(uuid4()), owner=owner, project=project, content=text
        )
        session.add(row)
    else:
        row.content = text
        row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return {
        "project": project,
        "content": row.content,
        "updated_at": isoformat(row.updated_at),
    }
