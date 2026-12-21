"""图读写：Excalidraw 场景、项目/模块/待办关联。"""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.changes.service import append_change
from app.modules.diagrams.models import Diagram
from app.modules.diagrams.schemas import DiagramUpdateRequest, DiagramUpsertRequest
from app.modules.diagrams.views import diagram_view
from app.modules.notebook.service import remove_item_placement
from app.modules.notes.service import normalize_todos


def _project_of(value: str | None) -> str | None:
    return (value or "").strip() or None


def _module_of(project: str | None, module: str | None) -> str | None:
    trimmed = (module or "").strip()
    return trimmed if project and trimmed else None


async def list_diagrams(
    session: AsyncSession,
    owner: str,
    keyword: str = "",
    project: str | None = None,
    module: str | None = None,
    todo: str | None = None,
) -> list[Diagram]:
    conditions = [Diagram.owner == owner]
    if keyword:
        conditions.append(Diagram.title.ilike(f"%{keyword}%"))
    if project:
        conditions.append(Diagram.project == project)
    if module:
        conditions.append(Diagram.module == module)
    result = await session.scalars(
        select(Diagram)
        .where(*conditions)
        .order_by(Diagram.updated_at.desc(), Diagram.name.asc())
    )
    rows = list(result)
    if todo:
        rows = [row for row in rows if todo in (row.todos or [])]
    return rows


async def find_diagram(
    session: AsyncSession, owner: str, name: str
) -> Diagram | None:
    return await session.scalar(
        select(Diagram).where(Diagram.owner == owner, Diagram.name == name)
    )


async def get_diagram(session: AsyncSession, owner: str, name: str) -> Diagram:
    diagram = await find_diagram(session, owner, name)
    if diagram is None:
        raise ApiError.not_found()
    return diagram


async def create_diagram(
    session: AsyncSession, owner: str, payload: DiagramUpsertRequest
) -> Diagram:
    project = _project_of(payload.project)
    diagram = Diagram(
        name=str(uuid4()),
        owner=owner,
        title=payload.title,
        scene=payload.scene or "",
        project=project,
        module=_module_of(project, payload.module),
        todos=normalize_todos(payload.todos),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(diagram)
    await session.commit()
    await session.refresh(diagram)
    await _log_change(session, diagram)
    return diagram


async def update_diagram(
    session: AsyncSession, owner: str, name: str, payload: DiagramUpdateRequest
) -> Diagram:
    diagram = await get_diagram(session, owner, name)
    fields = payload.model_fields_set
    if "title" in fields and payload.title:
        diagram.title = payload.title
    if "scene" in fields and payload.scene is not None:
        diagram.scene = payload.scene
    if "project" in fields:
        project = _project_of(payload.project)
        if project != diagram.project:
            # 换项目时旧模块不再属于新项目，除非本次一起传了模块
            diagram.module = None
        diagram.project = project
    if "module" in fields:
        diagram.module = _module_of(diagram.project, payload.module)
    elif "project" in fields:
        diagram.module = _module_of(diagram.project, diagram.module)
    if "todos" in fields:
        diagram.todos = normalize_todos(payload.todos)
    diagram.updated_at = utcnow()
    await session.commit()
    await session.refresh(diagram)
    await _log_change(session, diagram)
    return diagram


async def delete_diagram(session: AsyncSession, owner: str, name: str) -> None:
    diagram = await get_diagram(session, owner, name)
    await remove_item_placement(session, owner, "diagram", name)
    await session.delete(diagram)
    await session.commit()
    await append_change(session, owner, "diagram", name, deleted=True)


async def remove_todo_refs(session: AsyncSession, owner: str, todo_name: str) -> None:
    """待办删除后，把图里的引用一并清掉。"""
    diagrams = await session.scalars(
        select(Diagram).where(Diagram.owner == owner, Diagram.todos.is_not(None))
    )
    changed: list[Diagram] = []
    for diagram in diagrams:
        todos = list(diagram.todos or [])
        if todo_name in todos:
            diagram.todos = [item for item in todos if item != todo_name]
            changed.append(diagram)
    if changed:
        await session.commit()
        for diagram in changed:
            await _log_change(session, diagram)


async def clear_module_refs(
    session: AsyncSession, owner: str, project: str, modules: set[str]
) -> None:
    """项目删掉或改名后，图上的旧模块置空。"""
    if not modules:
        return
    rows = await session.scalars(
        select(Diagram).where(Diagram.owner == owner, Diagram.project == project)
    )
    changed: list[Diagram] = []
    for diagram in rows:
        if diagram.module in modules:
            diagram.module = None
            changed.append(diagram)
    if changed:
        await session.commit()
        for diagram in changed:
            await _log_change(session, diagram)


def updated_at_text(diagram: Diagram) -> str:
    return isoformat(diagram.updated_at) or ""


async def _log_change(session: AsyncSession, diagram: Diagram) -> None:
    await append_change(
        session,
        diagram.owner,
        "diagram",
        diagram.name,
        payload=diagram_view(diagram).model_dump(by_alias=True),
    )
