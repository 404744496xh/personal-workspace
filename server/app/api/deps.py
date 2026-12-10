"""请求依赖：鉴权与当前数据所有者。"""

import secrets

from fastapi import Header, Request

from app.api.errors import ApiError


def current_owner(
    request: Request,
    authorization: str | None = Header(default=None),
) -> str:
    """单用户模型：校验令牌后统一返回配置里的 owner。

    令牌为空时跳过校验，方便本机调试；部署时必须配置 WORKSPACE_TOKEN。
    """
    settings = request.app.state.settings
    if settings.workspace_token:
        expected = f"Bearer {settings.workspace_token}"
        if authorization is None or not secrets.compare_digest(authorization, expected):
            raise ApiError.unauthorized()
    return settings.workspace_owner
