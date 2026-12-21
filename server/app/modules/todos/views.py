"""待办的响应模型转换。"""

from app.core.db import isoformat
from app.modules.projects.status import normalize_status
from app.modules.todos.models import Todo
from app.modules.todos.schemas import TodoView
from app.shared.text import normalize_source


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
