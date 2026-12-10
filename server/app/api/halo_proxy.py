"""Halo 文章接口代理。

工作台的文章导入 / 关联仍由博客承担，前端调用的是 Halo 官方路径。
独立部署时不改前端，由本服务带上管理员令牌转发，避免把令牌暴露给浏览器。
"""

import httpx
from fastapi import APIRouter, Request, Response

from app.api.errors import ApiError

router = APIRouter(tags=["halo-proxy"])

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
PROXY_PREFIXES = ("/apis/api.console.halo.run/", "/apis/content.halo.run/")


@router.api_route(
    "/apis/api.console.halo.run/{path:path}", methods=METHODS, include_in_schema=False
)
@router.api_route(
    "/apis/content.halo.run/{path:path}", methods=METHODS, include_in_schema=False
)
async def proxy_halo(path: str, request: Request) -> Response:
    settings = request.app.state.settings
    base = (settings.halo_base_url or "").rstrip("/")
    if not base:
        raise ApiError(
            503,
            "POST_API_UNAVAILABLE",
            "未配置博客地址（HALO_BASE_URL），文章功能不可用",
        )

    target = f"{base}{request.url.path}"
    if request.url.query:
        target = f"{target}?{request.url.query}"

    headers = {"Accept": "application/json"}
    if settings.halo_token:
        headers["Authorization"] = f"Bearer {settings.halo_token}"
    content_type = request.headers.get("content-type")
    if content_type:
        headers["Content-Type"] = content_type

    body = await request.body()
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            upstream = await client.request(
                request.method, target, headers=headers, content=body or None
            )
    except httpx.HTTPError as error:
        raise ApiError.bad_request(f"文章接口请求失败：{error}") from error

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json"),
    )
