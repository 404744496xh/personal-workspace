"""注册、登录、登出与账号安全。"""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import server_settings
from app.core.db import get_session, isoformat
from app.core.deps import SESSION_COOKIE, Identity, current_identity
from app.core.errors import ApiError
from app.core.schemas import ApiModel
from app.modules.auth import service as auth
from app.modules.auth.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_AGE = 30 * 24 * 3600


class RegisterRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"username": "demo_user", "password": "demo123456", "displayName": "演示账号"}
        }
    )

    username: str = Field(
        min_length=3,
        max_length=32,
        description="用户名：3–32 位小写字母、数字、下划线或连字符，以字母或数字开头",
    )
    password: str = Field(description="密码：10–128 位，需同时包含字母和数字")
    display_name: str | None = Field(default=None, max_length=64, description="显示名称，最长 64，可空")


class LoginRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"username": "demo_user", "password": "demo123456"}}
    )

    username: str = Field(description="用户名")
    password: str = Field(description="密码")


class ProfileRequest(ApiModel):
    display_name: str | None = Field(
        default=None, max_length=64, description="显示名称；不传保持不变，传空串时回退为用户名"
    )
    avatar: str | None = Field(
        default=None,
        max_length=2048,
        description="头像：空串回退首字母头像、预设 SVG data URL 或本人图片附件地址",
    )


class PasswordRequest(ApiModel):
    old_password: str = Field(description="当前密码")
    new_password: str = Field(description="新密码：10–128 位，需同时包含字母和数字")


class TokenRequest(ApiModel):
    name: str | None = Field(default=None, max_length=64, description="令牌名称，最长 64，可空")


class UserView(ApiModel):
    username: str = Field(description="用户名（登录标识）")
    display_name: str = Field(description="显示名称")
    role: str = Field(description="角色：admin / member")
    avatar: str = Field(default="", description="头像地址；空串表示使用首字母头像")
    legacy: bool = Field(default=False, description="是否通过部署配置的 WORKSPACE_TOKEN 访问")


class TokenView(ApiModel):
    id: str = Field(description="令牌 id")
    name: str = Field(description="令牌名称")
    created_at: str = Field(description="创建时间（ISO 8601）")
    last_used_at: str | None = Field(default=None, description="最近使用时间（ISO 8601）")


class TokenCreatedView(TokenView):
    token: str = Field(description="令牌明文（pat_ 前缀），仅本次响应返回，请妥善保存")


def _view(user: User) -> UserView:
    return UserView(
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        avatar=user.avatar or "",
    )


def _set_cookie(response: Response, request: Request, raw: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        max_age=MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


async def _require_user(
    identity: Identity = Depends(current_identity),
    session: AsyncSession = Depends(get_session),
) -> User:
    if identity.user_id is None:
        raise ApiError.bad_request("当前是兼容令牌登录，请先注册账号再使用该功能")
    user = await session.get(User, identity.user_id)
    if user is None:
        raise ApiError.unauthorized()
    return user


@router.post("/register", response_model=UserView, summary="注册账号")
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserView:
    """创建新用户并立即写入会话 Cookie（自动登录）。用户名 3–32 位小写字母 / 数字 / 下划线 / 连字符，需以字母或数字开头；密码 10–128 位且同时包含字母和数字。第一个注册用户自动成为管理员；注册开关关闭时返回 403 `REGISTRATION_CLOSED`；用户名已存在返回 409。"""
    if not server_settings.registration_enabled(request.app.state.settings):
        raise ApiError(403, "REGISTRATION_CLOSED", "注册已关闭")
    user = await auth.register(
        session, payload.username, payload.password, payload.display_name
    )
    _, raw = await auth.authenticate(
        session, payload.username, payload.password, ip=request.client.host if request.client else None
    )
    _set_cookie(response, request, raw)
    return _view(user)


@router.post("/login", response_model=UserView, summary="登录")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserView:
    """校验用户名与密码并写入会话 Cookie。同一用户名 + IP 在 5 分钟内连续失败 5 次返回 429 `TOO_MANY_ATTEMPTS`；账号停用返回 403 `ACCOUNT_DISABLED`；凭据错误返回 401 `BAD_CREDENTIALS`。"""
    user, raw = await auth.authenticate(
        session,
        payload.username,
        payload.password,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    _set_cookie(response, request, raw)
    return _view(user)


@router.post("/logout", status_code=204, summary="退出登录")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> None:
    """吊销当前会话（若存在）并清除 `workspace_session` / `workspace_token` Cookie；未登录调用同样成功返回 204。"""
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        await auth.logout(session, raw)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("workspace_token", path="/")
    return None


@router.get("/me", response_model=UserView, summary="获取当前用户")
async def me(identity: Identity = Depends(current_identity)) -> UserView:
    """返回当前身份对应的用户信息（用户名、显示名称、角色、头像）。使用部署配置的兼容 `WORKSPACE_TOKEN` 登录时 `legacy=true`。"""
    return UserView(
        username=identity.username,
        display_name=identity.display_name,
        role=identity.role,
        avatar=identity.avatar or "",
        legacy=identity.is_legacy,
    )


@router.patch("/profile", response_model=UserView, summary="更新个人资料")
async def update_profile(
    payload: ProfileRequest,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> UserView:
    """局部更新显示名称与头像：未传字段保持不变；`displayName` 为空时回退为用户名；`avatar` 可传空串（回退默认首字母头像）、预设 SVG data URL 或本人图片附件地址。兼容令牌身份无法调用。"""
    fields = payload.model_fields_set
    if "display_name" in fields:
        user.display_name = (payload.display_name or "").strip()[:64] or user.username
    if "avatar" in fields:
        user.avatar = await auth.normalize_avatar(session, user.username, payload.avatar)
    await session.commit()
    await session.refresh(user)
    return _view(user)


@router.post("/password", status_code=204, summary="修改密码")
async def change_password(
    payload: PasswordRequest,
    request: Request,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """校验旧密码后更新为新密码，并吊销该用户其他设备的登录会话；当前浏览器会话保留。"""
    await auth.change_password(
        session,
        user,
        payload.old_password,
        payload.new_password,
        current_token=request.cookies.get(SESSION_COOKIE),
    )
    return None


@router.get("/tokens", response_model=list[TokenView], summary="查询个人 API 令牌")
async def list_tokens(
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> list[TokenView]:
    """返回当前用户的 API 令牌列表（id、名称、创建时间、最近使用时间），不包含令牌明文。"""
    rows = await auth.list_api_tokens(session, user)
    return [
        TokenView(
            id=row.id,
            name=row.name,
            created_at=isoformat(row.created_at) or "",
            last_used_at=isoformat(row.last_used_at),
        )
        for row in rows
    ]


@router.post("/tokens", response_model=TokenCreatedView, summary="创建个人 API 令牌")
async def create_token(
    payload: TokenRequest,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> TokenCreatedView:
    """创建个人访问令牌并返回 `token`（`pat_` 前缀）。明文只返回这一次，服务端只保存摘要；`name` 可空，最长 64 个字符。令牌通过请求头 `Authorization: Bearer <token>` 使用。"""
    row, raw = await auth.issue_api_token(session, user, payload.name or "")
    return TokenCreatedView(
        id=row.id,
        name=row.name,
        created_at=isoformat(row.created_at) or "",
        token=raw,
    )


@router.delete("/tokens/{token_id}", status_code=204, summary="吊销个人 API 令牌")
async def revoke_token(
    token_id: str,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """吊销当前用户指定的 API 令牌，之后使用该令牌的请求返回 401。"""
    await auth.revoke_api_token(session, user, token_id)
    return None
