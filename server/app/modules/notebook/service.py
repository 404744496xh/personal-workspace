"""笔记树读写：文件夹 CRUD 与文档/图的归属移动。"""

from uuid import uuid4

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.changes.service import append_change
from app.modules.diagrams.models import Diagram
from app.modules.notebook.models import (
    NotebookDiagram,
    NotebookFolder,
    NotebookItem,
    NotebookNote,
)
from app.modules.notebook.schemas import (
    NotebookFolderCreateRequest,
    NotebookFolderUpdateRequest,
    NotebookItemPlacementView,
    NotebookItemView,
    NotebookTreeView,
)
from app.modules.notebook.views import (
    folder_view,
    notebook_diagram_view,
    notebook_note_view,
)
from app.modules.notes.models import Note
from app.modules.rag import service as rag
from app.shared.text import excerpt_of

ITEM_KINDS = {"note", "diagram"}


def _clean_folder_id(folder_id: str | None) -> str | None:
    value = (folder_id or "").strip()
    return value or None


def _clean_title(title: str) -> str:
    return title.strip()


async def list_folders(session: AsyncSession, owner: str) -> list[NotebookFolder]:
    rows = await session.scalars(
        select(NotebookFolder)
        .where(NotebookFolder.owner == owner)
        .order_by(
            NotebookFolder.position.asc(),
            NotebookFolder.created_at.asc(),
            NotebookFolder.id.asc(),
        )
    )
    return list(rows)


async def get_folder(session: AsyncSession, owner: str, folder_id: str) -> NotebookFolder:
    folder = await session.scalar(
        select(NotebookFolder).where(
            NotebookFolder.owner == owner, NotebookFolder.id == folder_id
        )
    )
    if folder is None:
        raise ApiError.not_found()
    return folder


async def _ensure_parent(session: AsyncSession, owner: str, parent_id: str | None) -> None:
    if parent_id is None:
        return
    parent = await session.scalar(
        select(NotebookFolder).where(
            NotebookFolder.owner == owner, NotebookFolder.id == parent_id
        )
    )
    if parent is None:
        raise ApiError.bad_request("上级文件夹不存在")


async def _ensure_title_free(
    session: AsyncSession,
    owner: str,
    title: str,
    parent_id: str | None,
    exclude_id: str | None = None,
) -> None:
    stmt = select(NotebookFolder).where(
        NotebookFolder.owner == owner, NotebookFolder.title == title
    )
    if parent_id is None:
        stmt = stmt.where(NotebookFolder.parent_id.is_(None))
    else:
        stmt = stmt.where(NotebookFolder.parent_id == parent_id)
    rows = list(await session.scalars(stmt))
    if any(row.id != exclude_id for row in rows):
        raise ApiError.bad_request("同一目录下已有同名文件夹")


def _next_position(folders: list[NotebookFolder], parent_id: str | None) -> int:
    siblings = [
        folder.position
        for folder in folders
        if folder.parent_id == parent_id
    ]
    return max(siblings) + 1 if siblings else 0


async def create_folder(
    session: AsyncSession, owner: str, payload: NotebookFolderCreateRequest
) -> NotebookFolder:
    parent_id = _clean_folder_id(payload.parent_id)
    await _ensure_parent(session, owner, parent_id)
    title = _clean_title(payload.title)
    await _ensure_title_free(session, owner, title, parent_id)
    folders = await list_folders(session, owner)
    folder = NotebookFolder(
        id=str(uuid4()),
        owner=owner,
        title=title,
        parent_id=parent_id,
        position=_next_position(folders, parent_id),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(folder)
    await session.commit()
    await session.refresh(folder)
    return folder


async def update_folder(
    session: AsyncSession,
    owner: str,
    folder_id: str,
    payload: NotebookFolderUpdateRequest,
) -> NotebookFolder:
    folder = await get_folder(session, owner, folder_id)
    fields = payload.model_fields_set
    folders = await list_folders(session, owner)

    new_title = _clean_title(payload.title) if "title" in fields and payload.title else folder.title
    moved = "parent_id" in fields
    new_parent = folder.parent_id
    if moved:
        new_parent = _clean_folder_id(payload.parent_id)
        if new_parent == folder.id:
            raise ApiError.bad_request("不能把文件夹移动到自身")
        if new_parent is not None:
            by_id = {item.id: item for item in folders}
            if new_parent not in by_id:
                raise ApiError.bad_request("目标文件夹不存在")
            # 顺着目标文件夹往上找，碰到自己说明会形成环
            cursor: str | None = new_parent
            while cursor is not None:
                if cursor == folder.id:
                    raise ApiError.bad_request("不能把文件夹移动到自己的子文件夹下")
                cursor = by_id[cursor].parent_id if cursor in by_id else None

    if new_title != folder.title or new_parent != folder.parent_id:
        await _ensure_title_free(
            session, owner, new_title, new_parent, exclude_id=folder.id
        )
    folder.title = new_title
    if new_parent != folder.parent_id:
        folder.parent_id = new_parent
        folder.position = _next_position(folders, new_parent)
    folder.updated_at = utcnow()
    await session.commit()
    await session.refresh(folder)
    return folder


async def delete_folder(session: AsyncSession, owner: str, folder_id: str) -> None:
    folder = await get_folder(session, owner, folder_id)
    folders = await list_folders(session, owner)
    children: dict[str | None, list[NotebookFolder]] = {}
    for item in folders:
        children.setdefault(item.parent_id, []).append(item)
    doomed_ids: list[str] = []
    stack = [folder]
    while stack:
        current = stack.pop()
        doomed_ids.append(current.id)
        stack.extend(children.get(current.id, []))

    # 文件夹里的文档和图不跟着删除，上移到被删文件夹的上一级
    rows = list(
        await session.scalars(
            select(NotebookItem).where(
                NotebookItem.owner == owner, NotebookItem.folder_id.in_(doomed_ids)
            )
        )
    )
    for row in rows:
        if folder.parent_id is None:
            await session.delete(row)
        else:
            row.folder_id = folder.parent_id
            row.updated_at = utcnow()

    doomed = await session.scalars(
        select(NotebookFolder).where(
            NotebookFolder.owner == owner, NotebookFolder.id.in_(doomed_ids)
        )
    )
    for item in list(doomed):
        await session.delete(item)
    await session.commit()


async def move_item(
    session: AsyncSession,
    owner: str,
    kind: str,
    name: str,
    folder_id: str | None,
) -> NotebookItemPlacementView:
    if kind not in ITEM_KINDS:
        raise ApiError.bad_request("不支持的条目类型")
    model = NotebookNote if kind == "note" else NotebookDiagram
    exists = await session.scalar(
        select(model.name).where(model.owner == owner, model.name == name)
    )
    if exists is None:
        work_model = Note if kind == "note" else Diagram
        work_exists = await session.scalar(
            select(work_model.name).where(
                work_model.owner == owner, work_model.name == name
            )
        )
        if work_exists is not None:
            raise ApiError.bad_request("只能整理学习笔记与学习图，应用文档请留在文档页")
        raise ApiError.not_found()
    target = _clean_folder_id(folder_id)
    if target is not None:
        await _ensure_parent(session, owner, target)

    row = await session.scalar(
        select(NotebookItem).where(
            NotebookItem.owner == owner,
            NotebookItem.kind == kind,
            NotebookItem.name == name,
        )
    )
    if target is None:
        if row is not None:
            await session.delete(row)
            await session.commit()
    elif row is None:
        session.add(
            NotebookItem(
                owner=owner,
                kind=kind,
                name=name,
                folder_id=target,
                updated_at=utcnow(),
            )
        )
        await session.commit()
    else:
        row.folder_id = target
        row.updated_at = utcnow()
        await session.commit()
    return NotebookItemPlacementView(kind=kind, name=name, folder_id=target)


async def remove_item_placement(
    session: AsyncSession, owner: str, kind: str, name: str
) -> None:
    """文档/图被删除时清掉归属记录；调用方负责 commit。"""
    await session.execute(
        delete(NotebookItem).where(
            NotebookItem.owner == owner,
            NotebookItem.kind == kind,
            NotebookItem.name == name,
        )
    )


async def tree_payload(session: AsyncSession, owner: str) -> NotebookTreeView:
    folders = await list_folders(session, owner)
    valid_folder_ids = {folder.id for folder in folders}
    placements = {
        (row.kind, row.name): row.folder_id
        for row in await session.scalars(
            select(NotebookItem).where(NotebookItem.owner == owner)
        )
        if row.folder_id in valid_folder_ids
    }
    notes = list(
        await session.scalars(
            select(NotebookNote)
            .where(NotebookNote.owner == owner)
            .order_by(NotebookNote.updated_at.desc(), NotebookNote.name.asc())
        )
    )
    diagrams = list(
        await session.scalars(
            select(NotebookDiagram)
            .where(NotebookDiagram.owner == owner)
            .order_by(NotebookDiagram.updated_at.desc(), NotebookDiagram.name.asc())
        )
    )
    items: list[NotebookItemView] = []
    for note in notes:
        items.append(
            NotebookItemView(
                kind="note",
                name=note.name,
                title=note.title,
                folder_id=placements.get(("note", note.name)),
                project=None,
                module=None,
                tags=[],
                todos=[],
                summary=note.summary,
                excerpt=excerpt_of(note.content or ""),
                updated_at=isoformat(note.updated_at) or "",
            )
        )
    for diagram in diagrams:
        items.append(
            NotebookItemView(
                kind="diagram",
                name=diagram.name,
                title=diagram.title,
                folder_id=placements.get(("diagram", diagram.name)),
                project=None,
                module=None,
                tags=[],
                todos=[],
                summary=None,
                excerpt=None,
                updated_at=isoformat(diagram.updated_at) or "",
            )
        )
    return NotebookTreeView(
        folders=[folder_view(folder) for folder in folders],
        items=items,
    )


# ---------- 学习笔记 CRUD ----------

async def find_notebook_note(
    session: AsyncSession, owner: str, name: str
) -> NotebookNote | None:
    return await session.scalar(
        select(NotebookNote).where(
            NotebookNote.owner == owner, NotebookNote.name == name
        )
    )


async def get_notebook_note(session: AsyncSession, owner: str, name: str) -> NotebookNote:
    note = await find_notebook_note(session, owner, name)
    if note is None:
        raise ApiError.not_found()
    return note


async def list_notebook_notes(
    session: AsyncSession, owner: str, keyword: str = ""
) -> list[NotebookNote]:
    conditions = [NotebookNote.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(
            or_(NotebookNote.title.ilike(needle), NotebookNote.content.ilike(needle))
        )
    result = await session.scalars(
        select(NotebookNote)
        .where(*conditions)
        .order_by(NotebookNote.created_at.desc(), NotebookNote.name.asc())
    )
    return list(result)


async def create_notebook_note(
    session: AsyncSession,
    owner: str,
    title: str,
    content: str = "",
    summary: str | None = None,
) -> NotebookNote:
    note = NotebookNote(
        name=str(uuid4()),
        owner=owner,
        title=title,
        content=content or "",
        summary=(summary.strip()[:1000] or None) if summary is not None else None,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(note)
    await session.commit()
    await session.refresh(note)
    await _log_notebook_note_change(session, note)
    await rag.safe_index_note(session, note)
    return note


async def update_notebook_note(
    session: AsyncSession,
    owner: str,
    name: str,
    title: str,
    content: str | None,
    summary: str | None = None,
) -> NotebookNote:
    note = await get_notebook_note(session, owner, name)
    note.title = title
    note.content = content or ""
    if summary is not None:
        note.summary = summary.strip()[:1000] or None
    note.updated_at = utcnow()
    await session.commit()
    await session.refresh(note)
    await _log_notebook_note_change(session, note)
    await rag.safe_index_note(session, note)
    return note


async def update_notebook_note_summary(
    session: AsyncSession, owner: str, name: str, summary: str
) -> NotebookNote:
    note = await get_notebook_note(session, owner, name)
    trimmed = summary.strip()
    note.summary = trimmed[:1000] or None
    # 摘要不改变笔记的 updatedAt，避免列表排序跳动
    await session.commit()
    return note


async def delete_notebook_note(session: AsyncSession, owner: str, name: str) -> None:
    note = await get_notebook_note(session, owner, name)
    await remove_item_placement(session, owner, "note", name)
    await session.delete(note)
    await session.commit()
    await append_change(session, owner, "note", name, deleted=True)
    await rag.safe_delete_source(session, owner, "note", name)


async def _log_notebook_note_change(session: AsyncSession, note: NotebookNote) -> None:
    await append_change(
        session,
        note.owner,
        "note",
        note.name,
        payload=notebook_note_view(note).model_dump(by_alias=True),
    )


# ---------- 学习图 CRUD ----------

async def find_notebook_diagram(
    session: AsyncSession, owner: str, name: str
) -> NotebookDiagram | None:
    return await session.scalar(
        select(NotebookDiagram).where(
            NotebookDiagram.owner == owner, NotebookDiagram.name == name
        )
    )


async def get_notebook_diagram(
    session: AsyncSession, owner: str, name: str
) -> NotebookDiagram:
    diagram = await find_notebook_diagram(session, owner, name)
    if diagram is None:
        raise ApiError.not_found()
    return diagram


async def list_notebook_diagrams(
    session: AsyncSession, owner: str, keyword: str = ""
) -> list[NotebookDiagram]:
    conditions = [NotebookDiagram.owner == owner]
    if keyword:
        conditions.append(NotebookDiagram.title.ilike(f"%{keyword}%"))
    result = await session.scalars(
        select(NotebookDiagram)
        .where(*conditions)
        .order_by(NotebookDiagram.updated_at.desc(), NotebookDiagram.name.asc())
    )
    return list(result)


async def create_notebook_diagram(
    session: AsyncSession, owner: str, title: str, scene: str = ""
) -> NotebookDiagram:
    diagram = NotebookDiagram(
        name=str(uuid4()),
        owner=owner,
        title=title,
        scene=scene or "",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(diagram)
    await session.commit()
    await session.refresh(diagram)
    await _log_notebook_diagram_change(session, diagram)
    return diagram


async def update_notebook_diagram(
    session: AsyncSession,
    owner: str,
    name: str,
    *,
    title: str | None = None,
    scene: str | None = None,
    set_title: bool = False,
    set_scene: bool = False,
) -> NotebookDiagram:
    diagram = await get_notebook_diagram(session, owner, name)
    if set_title and title:
        diagram.title = title
    if set_scene and scene is not None:
        diagram.scene = scene
    diagram.updated_at = utcnow()
    await session.commit()
    await session.refresh(diagram)
    await _log_notebook_diagram_change(session, diagram)
    return diagram


async def delete_notebook_diagram(session: AsyncSession, owner: str, name: str) -> None:
    diagram = await get_notebook_diagram(session, owner, name)
    await remove_item_placement(session, owner, "diagram", name)
    await session.delete(diagram)
    await session.commit()
    await append_change(session, owner, "diagram", name, deleted=True)


async def _log_notebook_diagram_change(
    session: AsyncSession, diagram: NotebookDiagram
) -> None:
    await append_change(
        session,
        diagram.owner,
        "diagram",
        diagram.name,
        payload=notebook_diagram_view(diagram).model_dump(by_alias=True),
    )
