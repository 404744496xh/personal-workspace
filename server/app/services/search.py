"""关键词搜索：待办、项目、命令、文档各取前 8 条。

语义检索是后续 RAG 的事，这里保持插件的子串匹配行为。
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import QuickCommand
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.services.status import status_of

LIMIT_PER_TYPE = 8


@dataclass
class Hit:
    type: str
    name: str
    title: str
    meta: str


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

    hits: list[Hit] = []

    todos = await session.scalars(
        select(Todo)
        .where(Todo.owner == owner, Todo.dismissed.is_(False))
        .order_by(Todo.created_at.desc())
    )
    for todo in todos:
        project_title = project_titles.get(todo.project or "", "")
        if not _contains(
            keyword,
            todo.title,
            todo.detail,
            todo.reporter,
            todo.module,
            project_title,
        ):
            continue
        if project_title:
            meta = f"{project_title} / {todo.module}" if todo.module else project_title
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
            " ".join(project.links or []),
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

    notes = await session.scalars(
        select(Note).where(Note.owner == owner).order_by(Note.created_at.desc())
    )
    note_hits = [
        Hit(
            "note",
            note.name,
            note.title,
            project_titles.get(note.project or "", "文档"),
        )
        for note in notes
        if _contains(keyword, note.title, note.content)
    ][:LIMIT_PER_TYPE]
    hits.extend(note_hits)

    return hits
