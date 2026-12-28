"""报告生成接口：页面网关 /workspace/api/report 与旧 /report 别名。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.modules.reports import service as report
from app.modules.reports.schemas import ReportRequest, ReportResponse

pages_router = APIRouter(prefix="/workspace/api", tags=["workspace-page"])
router = APIRouter(tags=["legacy"])


async def _generate_report(
    payload: ReportRequest,
    owner: str,
    session: AsyncSession,
) -> ReportResponse:
    return await report.generate(
        session, owner, payload.view, payload.start, payload.end, payload.model_id
    )


@pages_router.post("/report", response_model=ReportResponse, summary="生成周报 / 月报 / 年终总结")
async def generate_report(
    payload: ReportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ReportResponse:
    """按项目汇总生成报告正文，返回 `{title, content, todo}`，不落库（前端自行保存）。body `{view, start, end, modelId?}`：`view` 为 `week|month|year`；`modelId` 可临时指定模型，否则使用设置中 report 功能的模型 / 当前模型。周报 / 月报会读取上一期报告标题对应文档的「下周 / 下月工作计划」章节作为承接依据；只统计 `purpose=work` 文档，自动排除归档 / 未打「工作」标签的项目与「写周报 / 年终总结」等事务性待办。"""
    return await _generate_report(payload, owner, session)


for _version in ("v2", "v3", "v4", "v5", "v6"):
    pages_router.add_api_route(
        f"/report-{_version}",
        generate_report,
        methods=["POST"],
        response_model=ReportResponse,
        include_in_schema=False,
    )


@router.post("/report", response_model=ReportResponse, summary="生成报告（旧入口）")
async def generate_report_legacy(
    payload: ReportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ReportResponse:
    """兼容旧客户端的 `/api/v1/report` 别名，参数与行为同 `POST /workspace/api/report`。新代码请使用页面网关地址。"""
    return await _generate_report(payload, owner, session)
