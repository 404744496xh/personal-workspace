"""页面网关接口（/workspace/api/*）。

这些接口跟着页面会话走：设置、报告生成、AI 测试、模板、摘要、导入。
前端把它们和 /apis 分开调用，是为了避免长请求走网关超时。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.db import get_session
from app.schemas.misc import (
    AiImportRequest,
    AiImportResponse,
    AiTestRequest,
    AiTestResult,
)
from app.schemas.note import NoteSummaryRequest, NoteSummaryResult
from app.schemas.search import ReportRequest, ReportResponse
from app.schemas.settings import (
    ReportDefaultsView,
    WorkspaceSettingsRequest,
    WorkspaceSettingsView,
    report_defaults,
)
from app.services import ai_import, note_templates, notes, report, settings

router = APIRouter(prefix="/workspace/api", tags=["workspace-page"])


@router.get("/settings", response_model=WorkspaceSettingsView)
async def settings_get(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceSettingsView:
    return await settings.get_settings(session, owner)


@router.put("/settings", response_model=WorkspaceSettingsView)
async def settings_save(
    payload: WorkspaceSettingsRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceSettingsView:
    return await settings.save_settings(session, owner, payload)


@router.get("/report-defaults", response_model=ReportDefaultsView)
async def get_report_defaults(
    _: str = Depends(current_owner),
) -> ReportDefaultsView:
    return report_defaults()


@router.post("/ai-test", response_model=AiTestResult)
async def test_ai(payload: AiTestRequest) -> AiTestResult:
    if not (
        payload.base_url.strip() and payload.model.strip() and payload.api_key.strip()
    ):
        raise ApiError.bad_request("请先填写接口地址、模型名和 API Key")
    from app.services.ai import AiClient

    result = await AiClient("", "", "").test_connection(
        payload.base_url, payload.model, payload.api_key
    )
    return AiTestResult(**result)


@router.get("/note-templates")
async def get_note_templates(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return {"templates": await note_templates.get_templates(session, owner)}


@router.put("/note-templates")
async def save_note_templates(
    payload: dict,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    templates = await note_templates.save_templates(
        session, owner, payload.get("templates")
    )
    return {"templates": templates}


@router.post("/note-summary", response_model=NoteSummaryResult)
async def note_summary(
    payload: NoteSummaryRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NoteSummaryResult:
    summary = await ai_import.summarize(
        session, owner, (payload.title or "").strip(), payload.content or ""
    )
    note_name = (payload.note or "").strip()
    if note_name:
        await notes.update_summary(session, owner, note_name, summary)
    return NoteSummaryResult(summary=summary)


@router.post("/ai-import", response_model=AiImportResponse)
async def ai_import_text(
    payload: AiImportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> AiImportResponse:
    text = (payload.text or "").strip()
    if not text:
        raise ApiError.bad_request("请先粘贴内容")
    if len(text) > 20_000:
        raise ApiError.bad_request("粘贴内容不能超过 20000 个字符")
    rows = await ai_import.analyze(session, owner, text, payload.project)
    return AiImportResponse(rows=rows)


async def _generate_report(
    payload: ReportRequest,
    owner: str,
    session: AsyncSession,
) -> ReportResponse:
    return await report.generate(
        session, owner, payload.view, payload.start, payload.end
    )


@router.post("/report", response_model=ReportResponse)
async def generate_report(
    payload: ReportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ReportResponse:
    return await _generate_report(payload, owner, session)


for _version in ("v2", "v3", "v4", "v5", "v6"):
    router.add_api_route(
        f"/report-{_version}",
        generate_report,
        methods=["POST"],
        response_model=ReportResponse,
        include_in_schema=False,
    )
