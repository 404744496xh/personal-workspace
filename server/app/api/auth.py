"""注册、登录、登出与账号安全。"""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SESSION_COOKIE, Identity, current_identity
from app.api.errors import ApiError
from app.db import get_session, isoformat
from app.models.user import User
from app.schemas.common import ApiModel
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_AGE = 30 * 24 * 3600


class RegisterRequest(ApiModel):
    username: str = Field(min_length=3, max_length=32)
    password: str
    display_name: str | None = Field(default=None, max_length=64)


class LoginRequest(ApiModel):
    username: str
    password: str


class ProfileRequest(ApiModel):
    display_name: str = Field(default="", max_length=64)


class PasswordRequest(ApiModel):
    old_password: str
    new_password: str


class TokenRequest(ApiModel):
    name: str | None = Field(default=None, max_length=64)


class UserView(ApiModel):
    username: str
    display_name: str
    role: str
    legacy: bool = False


class TokenView(ApiModel):
    id: str
    name: str
    created_at: str
    last_used_at: str | None = None


class TokenCreatedView(TokenView):
    token: str


def _view(user: User) -> UserView:
    return UserView(username=user.username, display_name=user.display_name, role=user.role)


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


@router.post("/register", response_model=UserView)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserView:
    if not request.app.state.settings.registration_enabled:
        raise ApiError(403, "REGISTRATION_CLOSED", "注册已关闭")
    user = await auth.register(
        session, payload.username, payload.password, payload.display_name
    )
    _, raw = await auth.authenticate(
        session, payload.username, payload.password, ip=request.client.host if request.client else None
    )
    _set_cookie(response, request, raw)
    return _view(user)


@router.post("/login", response_model=UserView)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserView:
    user, raw = await auth.authenticate(
        session,
        payload.username,
        payload.password,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    _set_cookie(response, request, raw)
    return _view(user)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> None:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        await auth.logout(session, raw)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("workspace_token", path="/")
    return None


@router.get("/me", response_model=UserView)
async def me(identity: Identity = Depends(current_identity)) -> UserView:
    return UserView(
        username=identity.username,
        display_name=identity.display_name,
        role=identity.role,
        legacy=identity.is_legacy,
    )


@router.patch("/profile", response_model=UserView)
async def update_profile(
    payload: ProfileRequest,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> UserView:
    user.display_name = payload.display_name.strip()[:64] or user.username
    await session.commit()
    return _view(user)


@router.post("/password", status_code=204)
async def change_password(
    payload: PasswordRequest,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await auth.change_password(
        session, user, payload.old_password, payload.new_password
    )
    return None


@router.get("/tokens", response_model=list[TokenView])
async def list_tokens(
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> list[TokenView]:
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


@router.post("/tokens", response_model=TokenCreatedView)
async def create_token(
    payload: TokenRequest,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> TokenCreatedView:
    row, raw = await auth.issue_api_token(session, user, payload.name or "")
    return TokenCreatedView(
        id=row.id,
        name=row.name,
        created_at=isoformat(row.created_at) or "",
        token=raw,
    )


@router.delete("/tokens/{token_id}", status_code=204)
async def revoke_token(
    token_id: str,
    user: User = Depends(_require_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await auth.revoke_api_token(session, user, token_id)
    return None
