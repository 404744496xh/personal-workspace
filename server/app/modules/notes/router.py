from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.notebook import service as notebook_service
from app.modules.notebook.views import notebook_note_summary_view, notebook_note_view
from app.modules.notes import ai_import
from app.modules.notes import service as notes
from app.modules.notes import templates as note_templates
from app.modules.notes.schemas import (
    AiEditRequest,
    AiEditResult,
    AiImportRequest,
    AiImportResponse,
    NoteSummaryRequest,
    NoteSummaryResult,
    NoteSummaryView,
    NoteUpsertRequest,
    NoteView,
)
from app.modules.notes.views import note_summary_view, note_view

router = APIRouter(prefix="/notes", tags=["notes"])
pages_router = APIRouter(prefix="/workspace/api", tags=["workspace-page"])


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[NoteSummaryView], summary="查询文档列表")
async def list_notes(
    keyword: str = Query(default="", description="按标题 / 正文搜索的关键词，最长 200 字符"),
    purpose: Literal["work", "study"] = Query(default="work", description="用途：work 应用文档（默认）/ study 学习笔记（兼容入口）"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[NoteSummaryView]:
    """返回摘要列表（含 220 字摘录），可用 `keyword` 搜索标题 / 正文。`purpose=work`（默认）读应用文档表 `workspace_notes`；`purpose=study` 作为兼容入口读取学习笔记表 `workspace_notebook_notes`。"""
    term = keyword.strip()[:200]
    if purpose == "study":
        rows = await notebook_service.list_notebook_notes(session, owner, term)
        return [notebook_note_summary_view(note) for note in rows]
    rows = await notes.list_notes(session, owner, term)
    return [note_summary_view(note) for note in rows]


@router.post("", response_model=NoteView, summary="创建文档")
async def create_note(
    payload: NoteUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    """body 含 `title/content/summary/tags/project/module/todos/purpose` 等；`title` 必填最长 200，`content` 最长 200000 字符。`purpose=study` 写入学习笔记表（只保存标题 / 正文 / 摘要，忽略项目 / 标签 / 待办），否则写入应用文档表 `workspace_notes`。"""
    if payload.purpose == "study":
        note = await notebook_service.create_notebook_note(
            session,
            owner,
            title=payload.title,
            content=payload.content or "",
            summary=payload.summary,
        )
        return notebook_note_view(note)
    return note_view(await notes.create_note(session, owner, payload))


@router.post("/ai-edit", response_model=AiEditResult, summary="AI 润色 / 改写文档")
async def ai_edit_note(
    payload: AiEditRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> AiEditResult:
    """请求体 `{content, instruction, title?, note?}`，`instruction` 不能为空；使用设置中的 AI 模型改写正文，返回 `{content}`。传 `note` 时额外带入所属项目、模块、标签与关联待办（最多 10 条）作为背景。"""
    if not payload.instruction.strip():
        raise ApiError.bad_request("请填写修改意见")
    content = await ai_import.edit_document(
        session, owner, payload.title, payload.content, payload.instruction, payload.note
    )
    return AiEditResult(content=content)


@router.get("/{name}", response_model=NoteView, summary="查询文档详情")
async def get_note(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    """按 `name` 读取文档详情；自动定位应用文档或学习笔记所在表。"""
    work = await notes.find_note(session, owner, name)
    if work is not None:
        return note_view(work)
    return notebook_note_view(await notebook_service.get_notebook_note(session, owner, name))


@router.put("/{name}", response_model=NoteView, summary="更新文档")
async def update_note(
    name: str,
    payload: NoteUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteView:
    """整体更新文档字段（PUT）；按 `name` 自动定位应用文档或学习笔记表，服务端刷新 `updatedAt`。学习笔记只更新标题 / 正文 / 摘要。"""
    work = await notes.find_note(session, owner, name)
    if work is not None:
        updated = await notes.update_note(session, owner, name, payload)
        return note_view(updated)
    updated_study = await notebook_service.update_notebook_note(
        session,
        owner,
        name,
        title=payload.title,
        content=payload.content,
        summary=payload.summary,
    )
    return notebook_note_view(updated_study)


@router.delete("/{name}", status_code=204, summary="删除文档")
async def delete_note(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除应用文档或学习笔记，需要 `?confirm=true`。"""
    work = await notes.find_note(session, owner, name)
    if work is not None:
        await notes.delete_note(session, owner, name)
    else:
        await notebook_service.delete_notebook_note(session, owner, name)
    return None


@pages_router.get("/note-templates", summary="读取笔记模板")
async def get_note_templates(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """返回 `{templates}`；`templates` 为 `null` 表示从未保存，前端使用内置默认模板。"""
    return {"templates": await note_templates.get_templates(session, owner)}


@pages_router.put("/note-templates", summary="保存笔记模板")
async def save_note_templates(
    payload: dict,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """请求体 `{templates}`，按当前用户覆盖保存笔记模板。"""
    templates = await note_templates.save_templates(session, owner, payload.get("templates"))
    return {"templates": templates}


@pages_router.post("/note-summary", response_model=NoteSummaryResult, summary="生成文档摘要")
async def note_summary(
    payload: NoteSummaryRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteSummaryResult:
    """按设置中的 AI 模型为 `{title?, content, note?}` 生成摘要并返回 `{summary}`；传 `note` 时回写该文档摘要（应用文档与学习笔记均支持），并带入所属项目 / 模块 / 标签作为背景。"""
    summary = await ai_import.summarize(
        session,
        owner,
        (payload.title or "").strip(),
        payload.content or "",
        payload.note,
    )
    note_name = (payload.note or "").strip()
    if note_name:
        work = await notes.find_note(session, owner, note_name)
        if work is not None:
            await notes.update_summary(session, owner, note_name, summary)
        else:
            await notebook_service.update_notebook_note_summary(
                session, owner, note_name, summary
            )
    return NoteSummaryResult(summary=summary)


@pages_router.post("/ai-import", response_model=AiImportResponse, summary="AI 拆解文本为待办")
async def ai_import_text(
    payload: AiImportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> AiImportResponse:
    """把自然语言文本拆解为待办草稿列表（返回 `{rows}`）。`text` 必填且最长 20000 字符；可选 `project` 作为背景，让模型按项目 / 模块归类。"""
    text = (payload.text or "").strip()
    if not text:
        raise ApiError.bad_request("请先粘贴内容")
    if len(text) > 20_000:
        raise ApiError.bad_request("粘贴内容不能超过 20000 个字符")
    rows = await ai_import.analyze(session, owner, text, payload.project)
    return AiImportResponse(rows=rows)
