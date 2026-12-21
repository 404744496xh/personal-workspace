from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, require_confirm
from app.modules.diagrams import service as diagrams
from app.modules.diagrams.schemas import (
    DiagramSummaryView,
    DiagramUpdateRequest,
    DiagramUpsertRequest,
    DiagramView,
)
from app.modules.diagrams.views import diagram_summary_view, diagram_view
from app.modules.notebook import service as notebook_service
from app.modules.notebook.views import (
    notebook_diagram_summary_view,
    notebook_diagram_view,
)

router = APIRouter(prefix="/diagrams", tags=["diagrams"])


@router.get("", response_model=list[DiagramSummaryView], summary="查询图列表")
async def list_diagrams(
    keyword: str = Query(default="", description="按标题搜索的关键词，最长 200 字符"),
    project: str | None = Query(default=None, description="按关联项目的 name 过滤"),
    module: str | None = Query(default=None, description="按模块标签过滤"),
    todo: str | None = Query(default=None, description="按关联待办的 name 过滤"),
    purpose: Literal["work", "study"] = Query(default="work", description="用途：work 应用图（默认）/ study 学习图（兼容入口）"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[DiagramSummaryView]:
    """返回摘要列表（不含 `scene`），可按 `keyword`、`project`、`module`、`todo` 过滤。`purpose=work`（默认）读应用图 `workspace_diagrams`；`purpose=study` 兼容读取学习图表。"""
    term = keyword.strip()[:200]
    if purpose == "study":
        rows = await notebook_service.list_notebook_diagrams(session, owner, term)
        return [notebook_diagram_summary_view(row) for row in rows]
    rows = await diagrams.list_diagrams(
        session,
        owner,
        keyword=term,
        project=(project or "").strip() or None,
        module=(module or "").strip() or None,
        todo=(todo or "").strip() or None,
    )
    return [diagram_summary_view(row) for row in rows]


@router.post("", response_model=DiagramView, summary="创建图")
async def create_diagram(
    payload: DiagramUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> DiagramView:
    """body `{title, scene?, project?, module?, todos?, purpose?}`；`scene` 为 Excalidraw JSON 文本，上限 6MB。`purpose=study` 写入学习图表（只保存标题 / 场景）。"""
    if payload.purpose == "study":
        diagram = await notebook_service.create_notebook_diagram(
            session, owner, title=payload.title, scene=payload.scene or ""
        )
        return notebook_diagram_view(diagram)
    return diagram_view(await diagrams.create_diagram(session, owner, payload))


@router.get("/{name}", response_model=DiagramView, summary="查询图详情")
async def get_diagram(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> DiagramView:
    """按 `name` 读取图详情（含 `scene`）；自动定位应用图或学习图表。"""
    work = await diagrams.find_diagram(session, owner, name)
    if work is not None:
        return diagram_view(work)
    return notebook_diagram_view(await notebook_service.get_notebook_diagram(session, owner, name))


@router.put("/{name}", response_model=DiagramView, summary="更新图")
async def update_diagram(
    name: str,
    payload: DiagramUpdateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> DiagramView:
    """局部更新（PATCH 语义的 PUT）：未出现在请求体中的字段保持不变，`scene` 缺省不覆盖；`module` 只在 `project` 非空时保留。"""
    work = await diagrams.find_diagram(session, owner, name)
    if work is not None:
        return diagram_view(await diagrams.update_diagram(session, owner, name, payload))
    fields = payload.model_fields_set
    updated = await notebook_service.update_notebook_diagram(
        session,
        owner,
        name,
        title=payload.title,
        scene=payload.scene,
        set_title="title" in fields,
        set_scene="scene" in fields,
    )
    return notebook_diagram_view(updated)


@router.delete("/{name}", status_code=204, summary="删除图")
async def delete_diagram(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除应用图或学习图，需要 `?confirm=true`。"""
    work = await diagrams.find_diagram(session, owner, name)
    if work is not None:
        await diagrams.delete_diagram(session, owner, name)
    else:
        await notebook_service.delete_notebook_diagram(session, owner, name)
    return None
