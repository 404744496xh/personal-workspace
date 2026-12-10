"""请求依赖：鉴权与当前数据所有者。"""

import secrets

from fastapi import Header, Request

from app.api.errors import ApiError
from app.services.storage import Storage

COOKIE_NAME = "workspace_token"


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def current_owner(
    request: Request,
    authorization: str | None = Header(default=None),
) -> str:
    """单用户模型：校验令牌后统一返回配置里的 owner。

    支持两种携带方式：请求头 Bearer（MCP / 脚本）和登录后写入的 Cookie（页面）。
    令牌为空时跳过校验，方便本机调试；部署时必须配置 WORKSPACE_TOKEN。
    """
    settings = request.app.state.settings
    if settings.workspace_token:
        expected = settings.workspace_token
        bearer = authorization[7:] if (authorization or "").startswith("Bearer ") else ""
        cookie = request.cookies.get(COOKIE_NAME, "")
        if not (
            secrets.compare_digest(bearer, expected)
            or secrets.compare_digest(cookie, expected)
        ):
            raise ApiError.unauthorized()
    return settings.workspace_owner
