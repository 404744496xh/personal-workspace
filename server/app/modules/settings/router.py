"""设置相关接口（/workspace/api）：工作台设置、报告默认值、AI 连接测试。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ai import AiClient
from app.core.db import get_session
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.settings import service as settings
from app.modules.settings.schemas import (
    AiTestRequest,
    AiTestResult,
    ReportDefaultsView,
    WorkspaceSettingsRequest,
    WorkspaceSettingsView,
    report_defaults,
)

pages_router = APIRouter(prefix="/workspace/api", tags=["workspace-page"])


@pages_router.get("/settings", response_model=WorkspaceSettingsView, summary="读取工作台设置")
async def settings_get(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceSettingsView:
    """返回当前用户设置：快捷键、AI 模型列表与各功能模型分配、报告抬头 / 要求 / 模板、自动报告与自动备份配置。未设置时返回默认值；`aiBaseUrl/aiModel/aiApiKey` 镜像当前选中的模型。"""
    return await settings.get_settings(session, owner)


@pages_router.put("/settings", response_model=WorkspaceSettingsView, summary="保存工作台设置")
async def settings_save(
    payload: WorkspaceSettingsRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceSettingsView:
    """局部更新设置（只修改传入字段）：快捷键最长 32；`aiModels` 最多 10 个（空行忽略，自动补 id）；`aiFeatureModels` 键支持 `report/todo_import/note_edit/note_summary/wiki/api_chat`；报告 / 备份时间格式 `HH:MM`；`autoBackupKeep` 为快照保留份数。返回保存后的完整设置。"""
    return await settings.save_settings(session, owner, payload)


@pages_router.get("/report-defaults", response_model=ReportDefaultsView, summary="读取报告默认要求与模板")
async def get_report_defaults(
    _: str = Depends(current_owner),
) -> ReportDefaultsView:
    """返回内置报告通用要求与周报 / 月报 / 年终总结三套模板（不读取用户设置）。"""
    return report_defaults()


@pages_router.post("/ai-test", response_model=AiTestResult, summary="测试 AI 接口连通性")
async def test_ai(
    payload: AiTestRequest,
    _: str = Depends(current_owner),
) -> AiTestResult:
    """使用传入的 `{baseUrl, model, apiKey}` 发起一次最小对话请求，返回 `{ok, model, latencyMs, reply}`；任一字段为空返回 400。"""
    if not (
        payload.base_url.strip() and payload.model.strip() and payload.api_key.strip()
    ):
        raise ApiError.bad_request("请先填写接口地址、模型名和 API Key")
    result = await AiClient("", "", "").test_connection(
        payload.base_url, payload.model, payload.api_key
    )
    return AiTestResult(**result)
