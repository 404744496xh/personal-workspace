"""后台管理接口：用户、调用日志、在线调接口。

只允许 admin 角色访问；权限判断复用 current_identity。
"""

import json
import time

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Identity, current_identity
from app.api.errors import ApiError
from app.db import get_session, isoformat
from app.models.user import User
from app.schemas.common import ApiModel
from app.services import audit, auth

router = APIRouter(prefix="/admin/api", tags=["admin"])

ALLOWED_CALL_PREFIXES = (
    "/apis/api.workspace.halo.run/v1alpha1/",
    "/workspace/api/",
)
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


class UserRow(ApiModel):
    id: str
    username: str
    display_name: str
    role: str
    disabled: bool
    created_at: str
    last_login_at: str | None = None


class CreateUserRequest(ApiModel):
    username: str = Field(min_length=3, max_length=32)
    password: str
    display_name: str | None = Field(default=None, max_length=64)
    role: str | None = None


class UpdateUserRequest(ApiModel):
    display_name: str | None = Field(default=None, max_length=64)
    role: str | None = None
    disabled: bool | None = None


class ResetPasswordRequest(ApiModel):
    password: str


class CallRequest(ApiModel):
    method: str = "GET"
    path: str
    body: str | None = None


class CallResult(ApiModel):
    status: int
    duration_ms: int
    content_type: str
    body: str
    headers: dict[str, str] = {}


async def require_admin(
    identity: Identity = Depends(current_identity),
) -> Identity:
    if not identity.is_admin:
        raise ApiError(403, "FORBIDDEN", "需要管理员权限")
    return identity


def _row(user: User) -> UserRow:
    return UserRow(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        disabled=user.disabled,
        created_at=isoformat(user.created_at) or "",
        last_login_at=isoformat(user.last_login_at),
    )


@router.get("/users", response_model=list[UserRow])
async def list_users(
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[UserRow]:
    users = await session.scalars(select(User).order_by(User.created_at.asc()))
    return [_row(user) for user in users]


@router.post("/users", response_model=UserRow)
async def create_user(
    payload: CreateUserRequest,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRow:
    user = await auth.register(
        session, payload.username, payload.password, payload.display_name
    )
    if payload.role in {"admin", "member"}:
        user.role = payload.role
        await session.commit()
    return _row(user)


@router.patch("/users/{user_id}", response_model=UserRow)
async def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRow:
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    if user.username == identity.username and (
        payload.disabled is True or payload.role == "member"
    ):
        raise ApiError.bad_request("不能停用或降级当前登录账号")
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()[:64] or user.username
    if payload.role in {"admin", "member"}:
        user.role = payload.role
    if payload.disabled is not None:
        user.disabled = payload.disabled
        if user.disabled:
            # 停用后立即让现有会话失效
            await auth.logout_all(session, user)
    await session.commit()
    return _row(user)


@router.post("/users/{user_id}/reset-password", status_code=204)
async def reset_password(
    user_id: str,
    payload: ResetPasswordRequest,
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    auth.validate_password(payload.password)
    user.password_hash = auth.hash_password(payload.password)
    await auth.logout_all(session, user)
    await session.commit()
    return None


@router.get("/stats")
async def stats(
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from sqlalchemy import func

    total = await session.scalar(select(func.count()).select_from(User)) or 0
    disabled = (
        await session.scalar(
            select(func.count()).select_from(User).where(User.disabled.is_(True))
        )
        or 0
    )
    admins = (
        await session.scalar(
            select(func.count()).select_from(User).where(User.role == "admin")
        )
        or 0
    )
    logs = audit.stats()
    return {
        "users": {"total": total, "disabled": disabled, "admins": admins},
        "requests": logs,
    }


@router.get("/logs")
async def list_logs(
    limit: int = 200,
    user: str = "",
    path: str = "",
    status: str = "",
    method: str = "",
    minutes: int = 0,
    _: Identity = Depends(require_admin),
) -> dict:
    return {
        "stats": audit.stats(),
        "items": audit.list_entries(
            limit=min(max(limit, 1), 500),
            username=user,
            path=path,
            status=status,
            method=method,
            minutes=minutes,
        ),
    }


@router.post("/call", response_model=CallResult)
async def call_api(
    payload: CallRequest,
    request: Request,
    _: Identity = Depends(require_admin),
) -> CallResult:
    method = payload.method.strip().upper()
    path = payload.path.strip()
    if method not in METHODS:
        raise ApiError.bad_request("method 不支持")
    if not path.startswith("/"):
        raise ApiError.bad_request("path 需以 / 开头")
    if not path.startswith(ALLOWED_CALL_PREFIXES):
        raise ApiError.bad_request("只允许调用工作台自身接口")

    headers = {"Accept": "application/json"}
    for name in ("cookie", "authorization", "content-type"):
        value = request.headers.get(name)
        if value:
            headers[name] = value
    if payload.body and "content-type" not in headers:
        headers["content-type"] = "application/json"

    started = time.perf_counter()
    transport = httpx.ASGITransport(app=request.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://internal") as client:
        response = await client.request(
            method, path, headers=headers, content=payload.body or None
        )
    duration = int((time.perf_counter() - started) * 1000)

    content_type = response.headers.get("content-type", "")
    body = response.text
    if "json" in content_type:
        try:
            body = json.dumps(response.json(), ensure_ascii=False, indent=2)
        except ValueError:
            pass
    if len(body) > 100_000:
        body = body[:100_000] + chr(10) + "…（响应过大，已截断）"
    return CallResult(
        status=response.status_code,
        duration_ms=duration,
        content_type=content_type,
        body=body,
        headers={
            key: value
            for key, value in response.headers.items()
            if key.lower() in {"content-type", "cache-control", "content-length"}
        },
    )
