"""笔记树的响应模型转换。"""

from app.core.db import isoformat
from app.modules.diagrams.schemas import DiagramSummaryView, DiagramView
from app.modules.notebook.models import NotebookDiagram, NotebookFolder, NotebookNote
from app.modules.notebook.schemas import NotebookFolderView
from app.modules.notes.schemas import NoteSummaryView, NoteView
from app.shared.text import excerpt_of


def folder_view(folder: NotebookFolder) -> NotebookFolderView:
    return NotebookFolderView(
        id=folder.id,
        title=folder.title,
        parent_id=folder.parent_id,
        position=folder.position,
    )


def notebook_note_view(note: NotebookNote) -> NoteView:
    return NoteView(
        name=note.name,
        title=note.title,
        content=note.content or "",
        summary=note.summary,
        tags=[],
        project=None,
        module=None,
        todos=[],
        purpose="study",
        updated_at=isoformat(note.updated_at) or "",
    )


def notebook_note_summary_view(note: NotebookNote) -> NoteSummaryView:
    return NoteSummaryView(
        name=note.name,
        title=note.title,
        excerpt=excerpt_of(note.content or ""),
        summary=note.summary,
        tags=[],
        project=None,
        module=None,
        todos=[],
        purpose="study",
        updated_at=isoformat(note.updated_at) or "",
    )


def notebook_diagram_view(diagram: NotebookDiagram) -> DiagramView:
    return DiagramView(
        name=diagram.name,
        title=diagram.title,
        scene=diagram.scene or "",
        project=None,
        module=None,
        todos=[],
        purpose="study",
        updated_at=isoformat(diagram.updated_at) or "",
    )


def notebook_diagram_summary_view(diagram: NotebookDiagram) -> DiagramSummaryView:
    return DiagramSummaryView(
        name=diagram.name,
        title=diagram.title,
        project=None,
        module=None,
        todos=[],
        purpose="study",
        updated_at=isoformat(diagram.updated_at) or "",
    )
