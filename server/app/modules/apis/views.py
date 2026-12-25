"""API 请求与发送历史的响应模型转换。"""

from app.core.db import isoformat
from app.modules.apis.models import ApiCallHistory, ApiRequest
from app.modules.apis.schemas import (
    ApiAuthConfig,
    ApiFormField,
    ApiHistoryDetailView,
    ApiHistorySnapshot,
    ApiHistorySummaryView,
    ApiRequestDocs,
    ApiRequestSummaryView,
    ApiRequestView,
)


def api_request_summary_view(row: ApiRequest) -> ApiRequestSummaryView:
    return ApiRequestSummaryView(
        name=row.name,
        title=row.title,
        project=row.project,
        group_name=row.group_name,
        method=row.method,
        url=row.url or "",
        environment=row.environment,
        source=row.source or "MANUAL",
        source_order=row.source_order,
        updated_at=isoformat(row.updated_at) or "",
    )


def api_request_view(row: ApiRequest) -> ApiRequestView:
    return ApiRequestView(
        name=row.name,
        title=row.title,
        project=row.project,
        group_name=row.group_name,
        method=row.method,
        url=row.url or "",
        environment=row.environment,
        source=row.source or "MANUAL",
        source_order=row.source_order,
        params=list(row.params or []),
        headers=list(row.headers or []),
        body_type=row.body_type or "none",
        body=row.body or "",
        form_fields=[
            ApiFormField(**item)
            for item in (row.form_fields or [])
            if isinstance(item, dict)
        ],
        auth=ApiAuthConfig(**(row.auth or {})),
        docs=ApiRequestDocs.model_validate(row.docs or {}),
        updated_at=isoformat(row.updated_at) or "",
    )


def history_summary_view(row: ApiCallHistory) -> ApiHistorySummaryView:
    return ApiHistorySummaryView(
        name=row.name,
        project=row.project,
        request_name=row.request_name,
        title=row.title or "",
        method=row.method,
        url=row.url or "",
        environment=row.environment,
        status_code=row.status_code,
        status_text=row.status_text or "",
        duration_ms=row.duration_ms,
        size_bytes=row.size_bytes,
        error=row.error,
        created_at=isoformat(row.created_at) or "",
    )


def history_detail_view(row: ApiCallHistory) -> ApiHistoryDetailView:
    snapshot = ApiHistorySnapshot(**(row.snapshot or {}))
    return ApiHistoryDetailView(
        name=row.name,
        project=row.project,
        request_name=row.request_name,
        title=row.title or "",
        method=row.method,
        url=row.url or "",
        environment=row.environment,
        status_code=row.status_code,
        status_text=row.status_text or "",
        duration_ms=row.duration_ms,
        size_bytes=row.size_bytes,
        error=row.error,
        snapshot=snapshot,
        created_at=isoformat(row.created_at) or "",
    )
