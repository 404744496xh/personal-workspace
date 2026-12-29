"""账号与会话。

密码用 Argon2id；会话和 API 令牌只存 sha256，数据库泄露也拿不到可用凭据。
"""

import base64
import binascii
import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import ApiError
from app.modules.admin import audit as admin_audit
from app.modules.attachments.models import Attachment
from app.modules.auth.models import ApiToken, User, UserSession

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{2,31}$")
SESSION_DAYS = 30
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW_SECONDS = 300
# 注册串行化锁：保证“第一个用户是管理员”并发时也只产生一个管理员
REGISTER_LOCK_KEY = 20261229

_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
_failures: dict[str, deque[float]] = defaultdict(deque)


def normalize_username(value: str | None) -> str:
    return (value or "").strip().lower()


def validate_username(value: str) -> str:
    username = normalize_username(value)
    if not USERNAME_PATTERN.fullmatch(username):
        raise ApiError.bad_request("用户名需为 3-32 位小写字母、数字、下划线或连字符，且以字母或数字开头")
    return username


def validate_password(value: str | None) -> str:
    password = value or ""
    if len(password) < 10:
        raise ApiError.bad_request("密码至少 10 位")
    if len(password) > 128:
        raise ApiError.bad_request("密码不能超过 128 位")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ApiError.bad_request("密码需同时包含字母和数字")
    return password


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _verify(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except Argon2Error:
        return False


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _rate_key(username: str, ip: str | None) -> str:
    return f"{username}:{ip or '-'}"


def _check_rate(username: str, ip: str | None) -> None:
    key = _rate_key(username, ip)
    attempts = _failures[key]
    now = time.monotonic()
    while attempts and now - attempts[0] > ATTEMPT_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= MAX_ATTEMPTS:
        raise ApiError(429, "TOO_MANY_ATTEMPTS", "尝试次数过多，请 5 分钟后再试")


def _record_failure(username: str, ip: str | None) -> None:
    _failures[_rate_key(username, ip)].append(time.monotonic())


def reset_rate_limit(username: str, ip: str | None) -> None:
    _failures.pop(_rate_key(username, ip), None)


async def get_user_by_username(
    session: AsyncSession, username: str
) -> User | None:
    return await session.scalar(select(User).where(User.username == username))


async def _lock_register(session: AsyncSession) -> None:
    """PostgreSQL 下用事务级 advisory lock 串行化注册；SQLite 单进程测试直接放行。"""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("select pg_advisory_xact_lock(:key)"), {"key": REGISTER_LOCK_KEY}
        )


async def register(
    session: AsyncSession,
    username: str,
    password: str,
    display_name: str | None = None,
) -> User:
    normalized = validate_username(username)
    validate_password(password)
    await _lock_register(session)
    if await get_user_by_username(session, normalized) is not None:
        raise ApiError.conflict("用户名已被注册")

    existing = await session.scalar(select(User.id).limit(1))
    user = User(
        username=normalized,
        display_name=(display_name or "").strip()[:64] or normalized,
        password_hash=hash_password(password),
        # 第一个注册的用户是管理员，方便管理后续账号
        role="member" if existing else "admin",
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise ApiError.conflict("用户名已被注册") from error
    await session.refresh(user)
    return user


async def authenticate(
    session: AsyncSession,
    username: str,
    password: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[User, str]:
    normalized = normalize_username(username)
    try:
        _check_rate(normalized, ip)
    except ApiError as error:
        await admin_audit.record_event(
            session,
            category="login",
            action="login.rate_limited",
            actor=normalized or "-",
            target=normalized,
            detail={"reason": error.message},
            ip=ip,
        )
        raise
    user = await get_user_by_username(session, normalized)
    if user is None or not _verify(password or "", user.password_hash):
        _record_failure(normalized, ip)
        await admin_audit.record_event(
            session,
            category="login",
            action="login.failed",
            actor=normalized or "-",
            target=normalized,
            detail={"reason": "用户名或密码不正确"},
            ip=ip,
        )
        raise ApiError(401, "BAD_CREDENTIALS", "用户名或密码不正确")
    if user.disabled:
        await admin_audit.record_event(
            session,
            category="login",
            action="login.disabled",
            actor=normalized or "-",
            target=normalized,
            detail={"reason": "账号已停用"},
            ip=ip,
        )
        raise ApiError(403, "ACCOUNT_DISABLED", "账号已停用，请联系管理员")
    reset_rate_limit(normalized, ip)

    raw = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=_digest(raw),
            expires_at=utcnow() + timedelta(days=SESSION_DAYS),
            user_agent=(user_agent or "")[:255] or None,
            ip=(ip or "")[:64] or None,
        )
    )
    user.last_login_at = utcnow()
    await session.commit()
    return user, raw


async def resolve_session(session: AsyncSession, raw: str | None) -> User | None:
    if not raw:
        return None
    row = await session.scalar(
        select(UserSession).where(UserSession.token_hash == _digest(raw))
    )
    if row is None:
        return None
    now = utcnow()
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        await session.delete(row)
        await session.commit()
        return None
    user = await session.get(User, row.user_id)
    if user is None or user.disabled:
        return None
    # 滑动续期：一天最多写一次，减少无谓更新
    last_seen = row.last_seen_at
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=UTC)
    if (now - last_seen).total_seconds() > 86400:
        row.last_seen_at = now
        row.expires_at = now + timedelta(days=SESSION_DAYS)
        await session.commit()
    return user


async def logout(session: AsyncSession, raw: str | None) -> None:
    if not raw:
        return
    await session.execute(
        delete(UserSession).where(UserSession.token_hash == _digest(raw))
    )
    await session.commit()


async def logout_all(session: AsyncSession, user: User) -> None:
    """停用账号或重置密码时，让该用户所有会话立即失效。"""
    await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await session.commit()


async def change_password(
    session: AsyncSession,
    user: User,
    old_password: str,
    new_password: str,
    *,
    current_token: str | None = None,
) -> None:
    if not _verify(old_password or "", user.password_hash):
        raise ApiError.bad_request("原密码不正确")
    if old_password == new_password:
        raise ApiError.bad_request("新密码不能与原密码相同")
    validate_password(new_password)
    user.password_hash = hash_password(new_password)
    # 改密后让其他设备下线；当前浏览器的会话继续有效
    conditions = [UserSession.user_id == user.id]
    if current_token:
        conditions.append(UserSession.token_hash != _digest(current_token))
    await session.execute(delete(UserSession).where(*conditions))
    await session.commit()


async def issue_api_token(
    session: AsyncSession, user: User, name: str
) -> tuple[ApiToken, str]:
    raw = f"pat_{secrets.token_urlsafe(32)}"
    row = ApiToken(
        user_id=user.id,
        name=(name or "").strip()[:64] or "未命名令牌",
        token_hash=_digest(raw),
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row, raw


async def resolve_api_token(session: AsyncSession, raw: str) -> User | None:
    if not raw.startswith("pat_"):
        return None
    row = await session.scalar(
        select(ApiToken).where(ApiToken.token_hash == _digest(raw), ApiToken.revoked.is_(False))
    )
    if row is None:
        return None
    user = await session.get(User, row.user_id)
    if user is None or user.disabled:
        return None
    row.last_used_at = utcnow()
    await session.commit()
    return user


async def list_api_tokens(session: AsyncSession, user: User) -> list[ApiToken]:
    rows = await session.scalars(
        select(ApiToken)
        .where(ApiToken.user_id == user.id, ApiToken.revoked.is_(False))
        .order_by(ApiToken.created_at.desc())
    )
    return list(rows)


async def revoke_api_token(session: AsyncSession, user: User, token_id: str) -> None:
    row = await session.scalar(
        select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user.id)
    )
    if row is None:
        raise ApiError.not_found()
    row.revoked = True
    await session.commit()


async def revoke_all_api_tokens(session: AsyncSession, user: User) -> int:
    """吊销某个用户的全部 API 令牌，返回本次吊销数量。"""
    result = await session.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user.id, ApiToken.revoked.is_(False))
        .values(revoked=True)
    )
    await session.commit()
    return int(result.rowcount or 0)


MAX_AVATAR_LENGTH = 2048
AVATAR_DATA_PREFIX = "data:image/svg+xml;base64,"
ATTACHMENT_AVATAR_PATTERN = re.compile(r"^/attachments/([A-Za-z0-9_-]{1,64})$")


async def normalize_avatar(session: AsyncSession, owner: str, raw: str | None) -> str:
    """校验并规范化头像值：空串（默认头像）、预设 SVG data URL 或本人图片附件。"""
    value = (raw or "").strip()
    if not value:
        return ""
    if len(value) > MAX_AVATAR_LENGTH:
        raise ApiError.bad_request("头像地址过长")
    attachment_match = ATTACHMENT_AVATAR_PATTERN.fullmatch(value)
    if attachment_match:
        row = await session.get(Attachment, attachment_match.group(1))
        if row is None or row.owner != owner:
            raise ApiError.bad_request("头像附件不存在")
        if not (row.content_type or "").startswith("image/"):
            raise ApiError.bad_request("头像只能使用图片附件")
        return value
    if value.startswith(AVATAR_DATA_PREFIX):
        encoded = value[len(AVATAR_DATA_PREFIX) :]
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ApiError.bad_request("头像数据格式不正确") from error
        if len(decoded) > 1500:
            raise ApiError.bad_request("头像数据过大")
        text = decoded.decode("utf-8", errors="replace").strip().lower()
        if not text.startswith("<svg") or any(
            token in text for token in ("<script", "javascript:", "onload", "onerror")
        ):
            raise ApiError.bad_request("头像图案不合法")
        return value
    raise ApiError.bad_request("头像格式不支持")
