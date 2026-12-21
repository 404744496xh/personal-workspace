"""关键词搜索：待办、项目、命令、文档各取前 8 条。

语义检索是后续 RAG 的事，这里保持插件的子串匹配行为。
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.apis.models import ApiRequest
from app.modules.commands.models import QuickCommand
from app.modules.diagrams.models import Diagram
from app.modules.notebook.models import NotebookDiagram, NotebookNote
from app.modules.notes.models import Note
from app.modules.projects.models import Project
from app.modules.projects.status import status_of
from app.modules.todos.models import Todo

LIMIT_PER_TYPE = 8


@dataclass
class Hit:
    type: str
    name: str
    title: str
    meta: str
    purpose: str | None = None


def status_label(status: str) -> str:
    return {
        "NOT_STARTED": "未开始",
        "TEST": "测试中",
        "RELEASED": "已上线",
        "MAINTENANCE": "维护中",
        "ACCEPTED": "已归档",
        "ARCHIVED": "已归档",
    }.get(status, "开发中")


def _contains(needle: str, *values: str | None) -> bool:
    lowered = needle.lower()
    return any(lowered in (value or "").lower() for value in values)


async def search(session: AsyncSession, owner: str, keyword: str) -> list[Hit]:
    if not keyword:
        return []

    projects = list(
        await session.scalars(
            select(Project).where(Project.owner == owner).order_by(Project.created_at.asc())
        )
    )
    project_titles = {project.name: project.title for project in projects}
    project_modules = {project.name: list(project.modules or []) for project in projects}

    hits: list[Hit] = []

    todos = await session.scalars(
        select(Todo)
        .where(Todo.owner == owner, Todo.dismissed.is_(False))
        .order_by(Todo.created_at.desc())
    )
    for todo in todos:
        project_title = project_titles.get(todo.project or "", "")
        # 模块只在仍属于该项目时才算有效，和历史脏数据保持一致
        module = todo.module if todo.module in project_modules.get(todo.project or "", []) else None
        if not _contains(
            keyword,
            todo.title,
            todo.detail,
            todo.reporter,
            module,
            project_title,
        ):
            continue
        if project_title:
            meta = f"{project_title} / {module}" if module else project_title
        else:
            meta = "未分类"
        hits.append(Hit("todo", todo.name, todo.title, meta))
        if len([hit for hit in hits if hit.type == "todo"]) >= LIMIT_PER_TYPE:
            break

    projects_hits = [
        Hit(
            "project",
            project.name,
            project.title,
            f"{len(project.modules or [])} 个标签 · {status_label(status_of(project))}",
        )
        for project in projects
        if _contains(
            keyword,
            project.title,
            project.note,
            " ".join(project.modules or []),
            " ".join(
                f"{env.get('name', '')} {env.get('url', '')}"
                for env in (project.environments or [])
                if isinstance(env, dict)
            ),
        )
    ][:LIMIT_PER_TYPE]
    hits.extend(projects_hits)

    commands = await session.scalars(
        select(QuickCommand)
        .where(QuickCommand.owner == owner)
        .order_by(QuickCommand.created_at.desc())
    )
    command_hits = [
        Hit("command", command.name, command.title, command.category or "未分类")
        for command in commands
        if _contains(keyword, command.title, command.command, command.note, command.category)
    ][:LIMIT_PER_TYPE]
    hits.extend(command_hits)

    work_notes = list(
        await session.scalars(
            select(Note).where(Note.owner == owner).order_by(Note.created_at.desc())
        )
    )
    study_notes = list(
        await session.scalars(
            select(NotebookNote)
            .where(NotebookNote.owner == owner)
            .order_by(NotebookNote.created_at.desc())
        )
    )
    note_candidates = [(note, "work") for note in work_notes] + [
        (note, "study") for note in study_notes
    ]
    note_candidates.sort(key=lambda item: item[0].created_at, reverse=True)
    note_hits: list[Hit] = []
    for note, purpose in note_candidates:
        if not _contains(keyword, note.title, note.content):
            continue
        meta = (
            "学习笔记"
            if purpose == "study"
            else project_titles.get(getattr(note, "project", None) or "", "文档")
        )
        note_hits.append(Hit("note", note.name, note.title, meta, purpose))
        if len(note_hits) >= LIMIT_PER_TYPE:
            break
    hits.extend(note_hits)

    work_diagrams = list(
        await session.scalars(
            select(Diagram)
            .where(Diagram.owner == owner)
            .order_by(Diagram.updated_at.desc())
        )
    )
    study_diagrams = list(
        await session.scalars(
            select(NotebookDiagram)
            .where(NotebookDiagram.owner == owner)
            .order_by(NotebookDiagram.updated_at.desc())
        )
    )
    diagram_candidates = [(diagram, "work") for diagram in work_diagrams] + [
        (diagram, "study") for diagram in study_diagrams
    ]
    diagram_candidates.sort(key=lambda item: item[0].updated_at, reverse=True)
    diagram_hits: list[Hit] = []
    for diagram, purpose in diagram_candidates:
        if not _contains(keyword, diagram.title):
            continue
        meta = (
            "学习图"
            if purpose == "study"
            else project_titles.get(getattr(diagram, "project", None) or "", "图")
        )
        diagram_hits.append(
            Hit("diagram", diagram.name, diagram.title, meta, purpose)
        )
        if len(diagram_hits) >= LIMIT_PER_TYPE:
            break
    hits.extend(diagram_hits)

    api_requests = await session.scalars(
        select(ApiRequest)
        .where(ApiRequest.owner == owner)
        .order_by(ApiRequest.updated_at.desc())
    )
    api_hits = [
        Hit(
            "api",
            request.name,
            request.title,
            project_titles.get(request.project or "", "API"),
        )
        for request in api_requests
        if _contains(keyword, request.title, request.url, request.method, request.group_name)
    ][:LIMIT_PER_TYPE]
    hits.extend(api_hits)

    return hits
