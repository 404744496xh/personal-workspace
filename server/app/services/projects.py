"""项目读写。

列表类字段统一去空白、保序、去重；标签最多 10 个，和插件一致。
"""

from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.db import isoformat, utcnow
from app.models.git_history import ProjectGitHistory
from app.models.project import Project
from app.models.todo import Todo
from app.schemas.project import ProjectUpsertRequest
from app.services.changes import append_change
from app.services.serializers import project_view
from app.services.status import (
    apply_status,
    ensure_status_history,
    normalize_status,
    normalize_status_history,
    status_of,
)
from app.services.text import normalize_source


def normalize_modules(modules: list[str] | None) -> list[str]:
    if not modules:
        return []
    seen: list[str] = []
    for module in modules:
        trimmed = module.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
    return seen


def normalize_links(links: list[str] | None) -> list[str]:
    if not links:
        return []
    seen: list[str] = []
    for link in links:
        trimmed = link.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
    return seen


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


def trim_to_null(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


async def list_projects(session: AsyncSession, owner: str) -> list[Project]:
    result = await session.scalars(
        select(Project)
        .where(Project.owner == owner)
        .order_by(Project.created_at.asc(), Project.name.asc())
    )
    return list(result)


async def get_project(session: AsyncSession, owner: str, name: str) -> Project:
    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == name)
    )
    if project is None:
        raise ApiError.not_found()
    return project


async def create_project(
    session: AsyncSession, owner: str, payload: ProjectUpsertRequest
) -> Project:
    status = normalize_status(payload.status)
    project = Project(
        name=str(uuid4()),
        owner=owner,
        title=payload.title,
        modules=normalize_modules(payload.modules),
        status=status,
        status_history=[{"status": status, "startedAt": isoformat(utcnow())}],
        note=trim_to_null(payload.note),
        links=normalize_links(payload.links),
        tags=normalize_tags(payload.tags),
        source=normalize_source(payload.source),
        report_excluded=bool(payload.report_excluded),
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)
    await _log_change(session, owner, project, deleted=False)
    return project


async def update_project(
    session: AsyncSession, owner: str, name: str, payload: ProjectUpsertRequest
) -> Project:
    project = await get_project(session, owner, name)
    previous_modules = list(project.modules or [])

    project.title = payload.title
    project.modules = normalize_modules(payload.modules)

    if payload.status_history is not None:
        history = normalize_status_history(payload.status_history)
        last_status = history[-1]["status"]
        if payload.status is not None and last_status != normalize_status(payload.status):
            raise ApiError.bad_request("状态时间线与当前状态不一致")
        project.status_history = history
        project.status = last_status
    elif payload.status is not None:
        apply_status(project, payload.status)
    else:
        project.status_history = ensure_status_history(project)

    if payload.note is not None:
        project.note = trim_to_null(payload.note)
    if payload.links is not None:
        project.links = normalize_links(payload.links)
    if payload.tags is not None:
        project.tags = normalize_tags(payload.tags)
    if payload.report_excluded is not None:
        project.report_excluded = payload.report_excluded

    await _clear_removed_module_refs(session, owner, name, previous_modules, project.modules)
    await session.commit()
    await session.refresh(project)
    await _log_change(session, owner, project, deleted=False)
    return project


async def rename_module(
    session: AsyncSession, owner: str, name: str, from_module: str, to: str
) -> Project:
    from_name = from_module.strip()
    to_name = to.strip()
    if not to_name:
        raise ApiError.bad_request("标签名称不能为空")
    if len(to_name) > 32:
        raise ApiError.bad_request("单个标签不能超过 32 个字符")

    project = await get_project(session, owner, name)
    modules = list(project.modules or [])
    if from_name not in modules:
        raise ApiError.bad_request("标签不存在")
    if from_name == to_name:
        return project
    if to_name in modules:
        raise ApiError.bad_request("已存在同名标签")

    project.modules = normalize_modules(
        [to_name if module == from_name else module for module in modules]
    )
    # 待办上的标签跟着改，避免出现项目里不存在的标签
    todos = await session.scalars(
        select(Todo).where(
            Todo.owner == owner, Todo.project == name, Todo.module == from_name
        )
    )
    for todo in todos:
        todo.module = to_name
    await session.commit()
    await session.refresh(project)
    await _log_change(session, owner, project, deleted=False)
    return project


async def delete_project(session: AsyncSession, owner: str, name: str) -> None:
    project = await get_project(session, owner, name)
    count = await session.scalar(
        select(func.count()).select_from(Todo).where(Todo.owner == owner, Todo.project == name)
    )
    if count:
        raise ApiError.conflict(f"该项目下还有 {count} 个待办，请先移动或删除待办")
    name_copy = project.name
    await session.execute(
        delete(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner, ProjectGitHistory.project == name
        )
    )
    await session.delete(project)
    await session.commit()
    await append_change(session, owner, "project", name_copy, deleted=True)


async def _log_change(
    session: AsyncSession, owner: str, project: Project, *, deleted: bool
) -> None:
    payload = None if deleted else project_view(project).model_dump(by_alias=True)
    await append_change(
        session, owner, "project", project.name, deleted=deleted, payload=payload
    )


async def _clear_removed_module_refs(
    session: AsyncSession,
    owner: str,
    name: str,
    previous_modules: list[str],
    next_modules: list[str],
) -> None:
    removed = set(previous_modules) - set(next_modules)
    if not removed:
        return
    todos = await session.scalars(
        select(Todo).where(Todo.owner == owner, Todo.project == name)
    )
    for todo in todos:
        if todo.module in removed:
            todo.module = None


def project_status(project: Project) -> str:
    return status_of(project)
