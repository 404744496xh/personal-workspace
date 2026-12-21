"""请求依赖：会话 / API 令牌鉴权与数据所有者。"""

import secrets
from dataclasses import dataclass

from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import ApiError
from app.core.storage import Storage
from app.modules.auth import service as auth

SESSION_COOKIE = "workspace_session"
# 兼容早期单令牌部署写入的 Cookie，后续可以删掉
LEGACY_COOKIE = "workspace_token"


@dataclass
class Identity:
    username: str
    display_name: str
    role: str
    user_id: str | None
    avatar: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_legacy(self) -> bool:
        return self.user_id is None


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_attachment_store(request: Request):
    return request.app.state.attachment_store


async def current_identity(
    request: Request,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> Identity:
    """优先 Authorization: Bearer，其次登录 Cookie。

    Bearer 既支持用户自己的 pat_ 令牌，也兼容旧的 WORKSPACE_TOKEN 配置。
    """
    settings = request.app.state.settings
    bearer = authorization[7:] if (authorization or "").startswith("Bearer ") else ""
    if bearer:
        if settings.workspace_token and secrets.compare_digest(
            bearer, settings.workspace_token
        ):
            request.state.username = settings.workspace_owner
            return Identity(
                username=settings.workspace_owner,
                display_name=settings.workspace_owner,
                role="admin",
                user_id=None,
            )
        user = await auth.resolve_api_token(session, bearer)
        if user is not None:
            request.state.username = user.username
            return Identity(
                username=user.username,
                display_name=user.display_name,
                role=user.role,
                user_id=user.id,
                avatar=user.avatar or "",
            )

    cookie = request.cookies.get(SESSION_COOKIE) or request.cookies.get(LEGACY_COOKIE)
    if cookie:
        if settings.workspace_token and secrets.compare_digest(
            cookie, settings.workspace_token
        ):
            request.state.username = settings.workspace_owner
            return Identity(
                username=settings.workspace_owner,
                display_name=settings.workspace_owner,
                role="admin",
                user_id=None,
            )
        user = await auth.resolve_session(session, cookie)
        if user is not None:
            request.state.username = user.username
            return Identity(
                username=user.username,
                display_name=user.display_name,
                role=user.role,
                user_id=user.id,
                avatar=user.avatar or "",
            )

    raise ApiError.unauthorized()


async def current_owner(identity: Identity = Depends(current_identity)) -> str:
    return identity.username


def require_confirm(confirm: bool = Query(default=False)) -> None:
    """删除类接口要求显式 confirm=true，和插件保持一致，避免误删。"""
    if not confirm:
        raise ApiError.bad_request("需要 confirm=true 才能删除")
