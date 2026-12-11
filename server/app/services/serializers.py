"""模型到响应模型的转换。字段顺序和命名与插件保持一致。"""

from app.db import isoformat
from app.models.command import QuickCommand
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.schemas.command import QuickCommandView
from app.schemas.note import NoteSummaryView, NoteView
from app.schemas.project import ProjectView, StatusChangeView
from app.schemas.todo import TodoView
from app.services.status import normalize_status, status_of
from app.services.text import excerpt_of, normalize_source


def project_view(project: Project) -> ProjectView:
    history = [
        StatusChangeView(
            status=normalize_status(item.get("status")),
            started_at=item.get("startedAt"),
        )
        for item in (project.status_history or [])
        if isinstance(item, dict) and item.get("status")
    ]
    if not history:
        history = [
            StatusChangeView(status=status_of(project), started_at=isoformat(project.created_at))
        ]
    return ProjectView(
        name=project.name,
        title=project.title,
        modules=list(project.modules or []),
        status=status_of(project),
        note=project.note,
        links=list(project.links or []),
        tags=list(project.tags or []),
        status_history=history,
        source=normalize_source(project.source),
        report_excluded=bool(project.report_excluded),
    )


def todo_view(todo: Todo) -> TodoView:
    return TodoView(
        name=todo.name,
        title=todo.title,
        detail=todo.detail or "",
        priority=todo.priority,
        project=todo.project,
        module=todo.module,
        project_status=normalize_status(todo.project_status) if todo.project_status else None,
        reporter=todo.reporter,
        due_date=todo.due_date,
        completed=bool(todo.completed),
        completed_at=isoformat(todo.completed_at),
        dismissed=bool(todo.dismissed),
        dismissed_at=isoformat(todo.dismissed_at),
        pinned=bool(todo.pinned),
        recurrence=todo.recurrence or "NONE",
        auto_generated=bool(todo.auto_generated),
        created_at=isoformat(todo.created_at),
        source=normalize_source(todo.source),
    )


def note_view(note: Note) -> NoteView:
    return NoteView(
        name=note.name,
        title=note.title,
        content=note.content or "",
        summary=note.summary,
        tags=list(note.tags or []),
        project=note.project,
        module=note.module,
        todos=list(note.todos or []),
        updated_at=isoformat(note.updated_at) or "",
        post=note.post,
    )


def note_summary_view(note: Note) -> NoteSummaryView:
    return NoteSummaryView(
        name=note.name,
        title=note.title,
        excerpt=excerpt_of(note.content or ""),
        summary=note.summary,
        tags=list(note.tags or []),
        project=note.project,
        module=note.module,
        todos=list(note.todos or []),
        updated_at=isoformat(note.updated_at) or "",
        post=note.post,
    )


def command_view(command: QuickCommand) -> QuickCommandView:
    return QuickCommandView(
        name=command.name,
        title=command.title,
        command=command.command,
        note=command.note,
        category=command.category,
        project=command.project,
        tags=list(command.tags or []),
    )
