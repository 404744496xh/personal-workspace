"""项目读写。

列表类字段统一去空白、保序、去重；标签最多 10 个，和插件一致。
"""

from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.changes.service import append_change
from app.modules.diagrams.models import Diagram
from app.modules.notes.models import Note
from app.modules.notes.views import note_view
from app.modules.projects.models import Project, ProjectAgents, ProjectGitHistory
from app.modules.projects.schemas import (
    ProjectEnvironmentAuth,
    ProjectUpsertRequest,
    default_environments,
    normalize_swagger_url,
)
from app.modules.projects.status import (
    apply_status,
    ensure_status_history,
    normalize_status,
    normalize_status_history,
    status_of,
)
from app.modules.projects.views import project_view
from app.modules.todos.models import Todo
from app.modules.todos.views import todo_view
from app.modules.wiki.models import ProjectWiki, ProjectWikiState
from app.shared.text import normalize_source

# 只有带这个标签的项目才进入 AI 报告（周报 / 月报 / 年终总结）
REPORT_PROJECT_TAG = "工作"


def normalize_modules(modules: list[str] | None) -> list[str]:
    if not modules:
        return []
    seen: list[str] = []
    for module in modules:
        trimmed = module.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
    return seen


def normalize_environments(items) -> list[dict]:
    if items is None:
        return []
    result: list[dict] = []
    seen: set[str] = set()
    for item in items:
        data = item.model_dump(by_alias=True) if hasattr(item, "model_dump") else dict(item)
        name = str(data.get("name") or "").strip()
        url = str(data.get("url") or "").strip()
        if not name and not url:
            continue
        if name in seen:
            continue
        seen.add(name)
        raw_variables = data.get("variables")
        variables: list[dict] = []
        seen_variables: set[str] = set()
        if isinstance(raw_variables, list):
            for variable in raw_variables:
                var_data = (
                    variable.model_dump(by_alias=True)
                    if hasattr(variable, "model_dump")
                    else dict(variable)
                    if isinstance(variable, dict)
                    else {}
                )
                var_key = str(var_data.get("key") or "").strip()
                if not var_key or var_key in seen_variables:
                    continue
                seen_variables.add(var_key)
                variables.append(
                    {"key": var_key[:64], "value": str(var_data.get("value") or "")[:2000]}
                )
                if len(variables) >= 50:
                    break
        raw_auth = data.get("auth")
        if hasattr(raw_auth, "model_dump"):
            raw_auth = raw_auth.model_dump(by_alias=True)
        try:
            auth = ProjectEnvironmentAuth(**(raw_auth if isinstance(raw_auth, dict) else {}))
        except (TypeError, ValueError):
            auth = ProjectEnvironmentAuth()
        result.append(
            {
                "name": name,
                "url": url,
                "variables": variables,
                "auth": auth.model_dump(by_alias=True),
            }
        )
        if len(result) >= 10:
            break
    return result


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


def normalize_repos(repos) -> list[dict]:
    """统一 id/空白，最多 10 个；同一 url 只保留一条。"""
    if not repos:
        return []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    result: list[dict] = []
    for repo in repos:
        data = repo.model_dump(by_alias=True) if hasattr(repo, "model_dump") else dict(repo)
        repo_id = str(data.get("id") or "").strip() or str(uuid4())
        if repo_id in seen_ids:
            repo_id = str(uuid4())
        seen_ids.add(repo_id)
        data["id"] = repo_id
        url = str(data.get("url") or "").strip()
        if url:
            if url in seen_urls:
                continue
            seen_urls.add(url)
            data["url"] = url
        else:
            data["url"] = None
        result.append(data)
        if len(result) >= 10:
            break
    return result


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
        environments=(
            normalize_environments(payload.environments)
            if payload.environments is not None
            else default_environments()
        ),
        swagger_url=normalize_swagger_url(payload.swagger_url),
        repos=normalize_repos(payload.repos),
        tags=normalize_tags(payload.tags),
        source=normalize_source(payload.source),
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
    previous_repos = list(project.repos or [])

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
    if payload.environments is not None:
        project.environments = normalize_environments(payload.environments)
    if "swagger_url" in payload.model_fields_set:
        project.swagger_url = normalize_swagger_url(payload.swagger_url)
    if payload.repos is not None:
        project.repos = normalize_repos(payload.repos)
    if payload.tags is not None:
        project.tags = normalize_tags(payload.tags)

    changed_todos, changed_notes = await _clear_removed_module_refs(
        session, owner, name, previous_modules, project.modules
    )
    if not previous_repos and project.repos:
        # 首次配置仓库时，把旧的「未关联仓库」历史归到第一个仓库
        await session.execute(
            update(ProjectGitHistory)
            .where(
                ProjectGitHistory.owner == owner,
                ProjectGitHistory.project == name,
                ProjectGitHistory.repo == "",
            )
            .values(repo=project.repos[0]["id"])
        )
    await session.commit()
    await session.refresh(project)
    await _log_change(session, owner, project, deleted=False)
    await _log_module_changes(session, changed_todos, changed_notes)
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
    changed_todos = list(
        await session.scalars(
            select(Todo).where(
                Todo.owner == owner, Todo.project == name, Todo.module == from_name
            )
        )
    )
    for todo in changed_todos:
        todo.module = to_name
    # 文档上的标签也要跟着改，否则按新标签筛选会漏掉这些文档
    changed_notes = list(
        await session.scalars(
            select(Note).where(
                Note.owner == owner, Note.project == name, Note.module == from_name
            )
        )
    )
    for note in changed_notes:
        note.module = to_name
    diagrams = await session.scalars(
        select(Diagram).where(
            Diagram.owner == owner, Diagram.project == name, Diagram.module == from_name
        )
    )
    for diagram in diagrams:
        diagram.module = to_name
    wiki_pages = await session.scalars(
        select(ProjectWiki).where(
            ProjectWiki.owner == owner,
            ProjectWiki.project == name,
            ProjectWiki.module == from_name,
        )
    )
    for page in wiki_pages:
        page.module = to_name
    await session.commit()
    await session.refresh(project)
    await _log_change(session, owner, project, deleted=False)
    await _log_module_changes(session, changed_todos, changed_notes)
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
    await session.execute(
        delete(ProjectWiki).where(
            ProjectWiki.owner == owner, ProjectWiki.project == name
        )
    )
    await session.execute(
        delete(ProjectWikiState).where(
            ProjectWikiState.owner == owner, ProjectWikiState.project == name
        )
    )
    await session.execute(
        delete(ProjectAgents).where(
            ProjectAgents.owner == owner, ProjectAgents.project == name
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


async def _log_module_changes(
    session: AsyncSession, todos: list[Todo], notes: list[Note]
) -> None:
    """模块改名或被移除后，把受影响的待办/文档变化也写进增量变更日志。"""
    for todo in todos:
        await append_change(
            session,
            todo.owner,
            "todo",
            todo.name,
            payload=todo_view(todo).model_dump(by_alias=True),
        )
    for note in notes:
        await append_change(
            session,
            note.owner,
            "note",
            note.name,
            payload=note_view(note).model_dump(by_alias=True),
        )


async def _clear_removed_module_refs(
    session: AsyncSession,
    owner: str,
    name: str,
    previous_modules: list[str],
    next_modules: list[str],
) -> tuple[list[Todo], list[Note]]:
    removed = set(previous_modules) - set(next_modules)
    if not removed:
        return [], []
    changed_todos: list[Todo] = []
    todos = await session.scalars(
        select(Todo).where(Todo.owner == owner, Todo.project == name)
    )
    for todo in todos:
        if todo.module in removed:
            todo.module = None
            changed_todos.append(todo)
    changed_notes: list[Note] = []
    notes = await session.scalars(
        select(Note).where(Note.owner == owner, Note.project == name)
    )
    for note in notes:
        if note.module in removed:
            note.module = None
            changed_notes.append(note)
    diagrams = await session.scalars(
        select(Diagram).where(Diagram.owner == owner, Diagram.project == name)
    )
    for diagram in diagrams:
        if diagram.module in removed:
            diagram.module = None
    wiki_pages = await session.scalars(
        select(ProjectWiki).where(ProjectWiki.owner == owner, ProjectWiki.project == name)
    )
    for page in wiki_pages:
        if page.module in removed:
            page.module = None
    return changed_todos, changed_notes


def project_status(project: Project) -> str:
    return status_of(project)
