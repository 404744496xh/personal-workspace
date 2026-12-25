from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, require_confirm
from app.core.errors import ApiError
from app.modules.apis import ai_assistant, swagger
from app.modules.apis import service as apis
from app.modules.apis.executor import execute_request
from app.modules.apis.schemas import (
    ApiAiChatRequest,
    ApiAiChatResponse,
    ApiHistoryDetailView,
    ApiHistorySummaryView,
    ApiRequestPayload,
    ApiRequestSummaryView,
    ApiRequestView,
    ApiSendRequest,
    ApiSendResponse,
    SwaggerImportRequest,
    SwaggerImportResponse,
)
from app.modules.apis.views import (
    api_request_summary_view,
    api_request_view,
    history_detail_view,
    history_summary_view,
)

router = APIRouter(prefix="/apis", tags=["apis"])


@router.get("", response_model=list[ApiRequestSummaryView], summary="查询 API 请求列表")
async def list_api_requests(
    keyword: str = Query(default="", description="搜索关键词，匹配标题、URL 与分组"),
    project: str | None = Query(default=None, description="按关联项目的 name 过滤"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[ApiRequestSummaryView]:
    """返回当前用户保存的 API 请求摘要（含 `groupName` / `environment` / `source` / `sourceOrder`，不含参数 / 请求体 / 文档），按更新时间倒序；`keyword` 匹配标题、URL 与分组，`project` 按关联项目过滤。"""
    rows = await apis.list_api_requests(
        session,
        owner,
        keyword=keyword.strip()[:200],
        project=(project or "").strip() or None,
    )
    return [api_request_summary_view(row) for row in rows]


@router.post("/send", response_model=ApiSendResponse, summary="代理发送 HTTP 请求")
async def send_api_request(
    payload: ApiSendRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiSendResponse:
    """由后端代理发送请求：只允许 http/https，超时 30 秒，响应体最多返回 2MB（超出时 `truncated=true`），返回状态码、耗时、大小、响应头与文本或 base64 响应体。

    - `{{baseUrl}}` 与 `{{变量}}` 替换、环境默认鉴权与自动 Token 获取由前端 / MCP 在调用前完成，后端不解析变量。
    - `params` 中 `location=path` 的项用于替换 URL 路径占位符 `{key}`（URL 编码），缺少时返回 400；其余启用项拼到查询串。
    - `bodyType` 为 `none|json|text|form-data`；FormData 通过 `formData` 文本字段与 `files`（key / filename / contentType / dataBase64）发送，`files` 最多 20 个。
    - 默认把成功或失败的发送记录写入发送历史（每用户保留最近 100 条）；`skipHistory=true` 时不写历史（自动登录 / 刷新 Token 调用使用）。
    - `snapshot` 可携带当前请求快照用于历史恢复（不保存文件内容）。
    """
    try:
        result = await execute_request(payload)
    except ApiError as error:
        if not payload.skip_history:
            try:
                await apis.record_history(session, owner, payload, None, error.message)
            except Exception:  # noqa: BLE001 - 历史记录失败不能影响发送结果
                pass
        raise
    if not payload.skip_history:
        try:
            await apis.record_history(session, owner, payload, result, None)
        except Exception:  # noqa: BLE001 - 历史记录失败不能影响发送结果
            pass
    return result


@router.post("/ai/chat", response_model=ApiAiChatResponse, summary="API 调试 AI 助手对话")
async def api_ai_chat(
    payload: ApiAiChatRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiAiChatResponse:
    """使用设置中的当前 AI 模型进行多轮对话，返回 `{reply, suggestion?}`。`messages` 最多 30 条（服务端取最近 20 条），最后一条必须是用户消息。`context` 可传 `projectName` / `requestName`，后端据此补齐项目环境、当前请求 Swagger 文档与同项目匹配接口文档（匹配不到时给压缩接口清单）；敏感请求头 / 参数会脱敏为 `***`。`suggestion` 只包含需要修改的字段（`method/url/params/headers/bodyType/body`）。"""
    return await ai_assistant.chat(session, owner, payload)


@router.post("/swagger/import", response_model=SwaggerImportResponse, summary="导入 / 同步 Swagger 接口")
async def import_swagger(
    payload: SwaggerImportRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SwaggerImportResponse:
    """导入 OpenAPI 3.x 或 Swagger 2.0 JSON：传 `content` 直接解析，或传 `sourceUrl` 由后端拉取（可按 `environment` 复用项目环境默认鉴权与自动登录）。`sync=true` 时按「方法 + 路径」覆盖规格字段、分组与 `docs`，保留已选环境与认证，并删除文档中已不存在的 SWAGGER 导入接口（手动创建请求不受影响）；仅规格实际变化的接口计入 `updated`，未变化接口计入 `skipped`，删除的接口计入 `removed` 并在 `removedNames` 返回；`sync=false` 时已存在请求跳过且不删除。返回 `{sourceUrl, total, created, updated, skipped, removed, removedNames}`，`swaggerUrl` 会回写到项目。"""
    return await swagger.import_swagger(session, owner, payload)


@router.get("/history", response_model=list[ApiHistorySummaryView], summary="查询发送历史列表")
async def list_api_history(
    keyword: str = Query(default="", description="搜索关键词，匹配标题、URL 与分组"),
    project: str | None = Query(default=None, description="按关联项目的 name 过滤"),
    limit: int = Query(default=50, ge=1, le=200, description="返回条数，1–200"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[ApiHistorySummaryView]:
    """返回当前用户的发送历史摘要，按时间倒序；支持 `keyword`、`project` 与 `limit`（默认 50，范围 1–200）。"""
    rows = await apis.list_history(
        session,
        owner,
        keyword=keyword.strip()[:200],
        project=(project or "").strip() or None,
        limit=limit,
    )
    return [history_summary_view(row) for row in rows]


@router.delete("/history", status_code=204, summary="清空发送历史")
async def clear_api_history(
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """清空当前用户全部发送历史，需要 `?confirm=true`；返回 204。"""
    await apis.clear_history(session, owner)
    return None


@router.get("/history/{name}", response_model=ApiHistoryDetailView, summary="查询单条发送历史")
async def get_api_history(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiHistoryDetailView:
    """按 `name` 返回历史详情，含请求快照 `snapshot`（文件内容不保存，恢复后需重新选择文件）。"""
    return history_detail_view(await apis.get_history(session, owner, name))


@router.delete("/history/{name}", status_code=204, summary="删除单条发送历史")
async def delete_api_history(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除指定发送历史记录，需要 `?confirm=true`；返回 204。"""
    await apis.delete_history(session, owner, name)
    return None


@router.get("/{name}", response_model=ApiRequestView, summary="查询 API 请求详情")
async def get_api_request(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiRequestView:
    """按 `name` 返回完整请求配置：参数、请求头、FormData 字段、认证、Swagger 文档 `docs` 与更新时间。"""
    return api_request_view(await apis.get_api_request(session, owner, name))


@router.post("", response_model=ApiRequestView, summary="创建 API 请求")
async def create_api_request(
    payload: ApiRequestPayload,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiRequestView:
    """保存一条 API 请求。`title` 与 `url` 必填；`method` 支持 `GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS`，`bodyType` 为 `none|json|text|form-data`；`params` / `headers` / `formFields` 各最多 50 项；`auth.type` 支持 `none|environment|bearer|basic|apiKey`；`groupName` 与 `environment` 只在关联项目后保存。"""
    return api_request_view(await apis.create_api_request(session, owner, payload))


@router.put("/{name}", response_model=ApiRequestView, summary="更新 API 请求")
async def update_api_request(
    name: str,
    payload: ApiRequestPayload,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ApiRequestView:
    """整体替换请求配置（PUT）；不传 `docs` 时保留已有 Swagger 文档，列表字段整体替换时按 `key` 保留已有 `description`。"""
    return api_request_view(await apis.update_api_request(session, owner, name, payload))


@router.delete("/{name}", status_code=204, summary="删除 API 请求")
async def delete_api_request(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除指定 API 请求，需要 `?confirm=true`；返回 204。"""
    await apis.delete_api_request(session, owner, name)
    return None
