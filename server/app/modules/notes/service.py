"""文档读写：列表摘要、正文、与待办/报告的关联。"""

from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.changes.service import append_change
from app.modules.notebook.service import remove_item_placement
from app.modules.notes.models import Note
from app.modules.notes.schemas import NoteUpsertRequest
from app.modules.notes.views import note_view
from app.modules.rag import service as rag

MAX_TAGS = 10
MAX_TODOS = 50


def normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: list[str] = []
    for tag in tags:
        trimmed = tag.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
        if len(seen) >= MAX_TAGS:
            break
    return seen


def normalize_todos(todos: list[str] | None) -> list[str]:
    if not todos:
        return []
    seen: list[str] = []
    for todo in todos:
        trimmed = todo.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
        if len(seen) >= MAX_TODOS:
            break
    return seen


async def list_notes(
    session: AsyncSession, owner: str, keyword: str
) -> list[Note]:
    conditions = [Note.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(or_(Note.title.ilike(needle), Note.content.ilike(needle)))
    result = await session.scalars(
        select(Note).where(*conditions).order_by(Note.created_at.desc(), Note.name.asc())
    )
    return list(result)


async def find_note(session: AsyncSession, owner: str, name: str) -> Note | None:
    return await session.scalar(
        select(Note).where(Note.owner == owner, Note.name == name)
    )


async def get_note(session: AsyncSession, owner: str, name: str) -> Note:
    note = await find_note(session, owner, name)
    if note is None:
        raise ApiError.not_found()
    return note


def _apply(note: Note, payload: NoteUpsertRequest) -> None:
    note.title = payload.title
    note.content = payload.content or ""
    note.tags = normalize_tags(payload.tags)
    project = (payload.project or "").strip() or None
    note.project = project
    module = (payload.module or "").strip()
    note.module = module if project and module else None
    note.todos = normalize_todos(payload.todos)
    if payload.summary is not None:
        summary = payload.summary.strip()
        note.summary = summary[:1000] or None
    note.updated_at = utcnow()


async def create_note(
    session: AsyncSession,
    owner: str,
    payload: NoteUpsertRequest,
) -> Note:
    note = Note(name=str(uuid4()), owner=owner, created_at=utcnow())
    _apply(note, payload)
    session.add(note)
    await session.commit()
    await session.refresh(note)
    await _log_change(session, note)
    await rag.safe_index_note(session, note)
    return note


async def update_note(
    session: AsyncSession,
    owner: str,
    name: str,
    payload: NoteUpsertRequest,
) -> Note:
    note = await get_note(session, owner, name)
    _apply(note, payload)
    await session.commit()
    await session.refresh(note)
    await _log_change(session, note)
    await rag.safe_index_note(session, note)
    return note


async def save_report_note(
    session: AsyncSession, owner: str, title: str, content: str, todo_name: str
) -> Note:
    """定时报告用：同名文档就地更新，避免每周堆一篇重复文档。"""
    existing = await session.scalar(
        select(Note).where(Note.owner == owner, Note.title == title)
    )
    if existing is None:
        note = Note(
            name=str(uuid4()),
            owner=owner,
            title=title,
            content=content,
            summary=None,
            tags=[],
            project=None,
            module=None,
            todos=[todo_name] if todo_name else [],
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(note)
        await session.commit()
        await session.refresh(note)
        await _log_change(session, note)
        await rag.safe_index_note(session, note)
        return note

    existing.content = content
    existing.summary = None
    existing.updated_at = utcnow()
    if todo_name and todo_name not in (existing.todos or []):
        existing.todos = normalize_todos([*(existing.todos or []), todo_name])
    await session.commit()
    await session.refresh(existing)
    await _log_change(session, existing)
    await rag.safe_index_note(session, existing)
    return existing


async def update_summary(
    session: AsyncSession, owner: str, name: str, summary: str
) -> Note:
    note = await get_note(session, owner, name)
    trimmed = summary.strip()
    note.summary = trimmed[:1000] or None
    # 摘要不改变文档的 updatedAt，避免列表排序跳动
    await session.commit()
    return note


async def delete_note(session: AsyncSession, owner: str, name: str) -> None:
    note = await get_note(session, owner, name)
    await remove_item_placement(session, owner, "note", name)
    await session.delete(note)
    await session.commit()
    await append_change(session, owner, "note", name, deleted=True)
    await rag.safe_delete_source(session, owner, "note", name)


async def remove_todo_refs(session: AsyncSession, owner: str, todo_name: str) -> None:
    notes = await session.scalars(
        select(Note).where(Note.owner == owner, Note.todos.is_not(None))
    )
    changed: list[Note] = []
    for note in notes:
        todos = list(note.todos or [])
        if todo_name in todos:
            note.todos = [item for item in todos if item != todo_name]
            changed.append(note)
    if changed:
        await session.commit()
        # 删待办会顺带改文档，增量同步端必须收到这些文档的变更
        for note in changed:
            await _log_change(session, note)


def updated_at_text(note: Note) -> str:
    return isoformat(note.updated_at) or ""


async def _log_change(session: AsyncSession, note: Note) -> None:
    await append_change(
        session,
        note.owner,
        "note",
        note.name,
        payload=note_view(note).model_dump(by_alias=True),
    )
