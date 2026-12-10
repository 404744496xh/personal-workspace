from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.api.views import note_summary_view, note_view
from app.db import get_session
from app.schemas.note import (
    AiEditRequest,
    AiEditResult,
    NoteSummaryView,
    NoteUpsertRequest,
    NoteView,
)
from app.services import ai_import, notes

router = APIRouter(prefix="/notes", tags=["notes"])


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[NoteSummaryView])
async def list_notes(
    keyword: str = "",
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[NoteSummaryView]:
    rows = await notes.list_notes(session, owner, keyword.strip()[:200])
    return [note_summary_view(note) for note in rows]


@router.post("", response_model=NoteView)
async def create_note(
    payload: NoteUpsertRequest,
    link_post: str | None = Query(default=None, alias="linkPost"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    if link_post:
        note = await notes.import_note_from_post(session, owner, link_post, payload)
    else:
        note = await notes.create_note(session, owner, payload)
    return note_view(note)


@router.post("/ai-edit", response_model=AiEditResult)
async def ai_edit_note(
    payload: AiEditRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> AiEditResult:
    if not payload.instruction.strip():
        raise ApiError.bad_request("请填写修改意见")
    content = await ai_import.edit_document(
        session, owner, payload.title, payload.content, payload.instruction
    )
    return AiEditResult(content=content)


@router.get("/{name}", response_model=NoteView)
async def get_note(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    return note_view(await notes.get_note(session, owner, name))


@router.put("/{name}", response_model=NoteView)
async def update_note(
    name: str,
    payload: NoteUpsertRequest,
    link_post: str | None = Query(default=None, alias="linkPost"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    return note_view(
        await notes.update_note(session, owner, name, payload, post=link_post)
    )


@router.delete("/{name}", status_code=204)
async def delete_note(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    await notes.delete_note(session, owner, name)
    return None
