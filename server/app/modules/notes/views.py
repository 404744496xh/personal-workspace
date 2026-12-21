"""文档的响应模型转换。"""

from app.core.db import isoformat
from app.modules.notes.models import Note
from app.modules.notes.schemas import NoteSummaryView, NoteView
from app.shared.text import excerpt_of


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
        purpose="work",
        updated_at=isoformat(note.updated_at) or "",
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
        purpose="work",
        updated_at=isoformat(note.updated_at) or "",
    )
