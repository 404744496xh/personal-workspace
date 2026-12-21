"""管理员操作审计与登录失败记录。"""

from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.modules.admin.models import AdminAuditEvent

ACTION_LABELS = {
    "user.create": "创建用户",
    "user.update_profile": "修改显示名称",
    "user.role": "调整角色",
    "user.disable": "停用账号",
    "user.enable": "启用账号",
    "user.reset_password": "重置密码",
    "user.force_logout": "强制下线",
    "user.revoke_tokens": "吊销全部令牌",
    "system.registration": "修改注册开关",
    "login.failed": "登录失败",
    "login.disabled": "停用账号尝试登录",
    "login.rate_limited": "登录尝试过多",
}


def add_event(
    session: AsyncSession,
    *,
    category: str,
    action: str,
    actor: str,
    target: str = "",
    detail: dict | None = None,
    ip: str | None = None,
) -> None:
    session.add(
        AdminAuditEvent(
            category=category,
            action=action,
            actor=actor or "-",
            target=target or "",
            detail=detail or {},
            ip=(ip or "")[:64],
        )
    )


async def record_event(
    session: AsyncSession,
    *,
    category: str,
    action: str,
    actor: str,
    target: str = "",
    detail: dict | None = None,
    ip: str | None = None,
) -> None:
    add_event(
        session,
        category=category,
        action=action,
        actor=actor,
        target=target,
        detail=detail,
        ip=ip,
    )
    await session.commit()


def event_view(row: AdminAuditEvent) -> dict:
    return {
        "id": row.id,
        "time": isoformat(row.created_at) or "",
        "category": row.category,
        "action": row.action,
        "label": ACTION_LABELS.get(row.action, row.action),
        "actor": row.actor,
        "target": row.target,
        "detail": row.detail or {},
        "ip": row.ip,
    }


async def list_events(
    session: AsyncSession,
    *,
    category: str = "",
    query: str = "",
    minutes: int = 0,
    limit: int = 200,
) -> list[AdminAuditEvent]:
    stmt = select(AdminAuditEvent).order_by(AdminAuditEvent.created_at.desc())
    if category:
        stmt = stmt.where(AdminAuditEvent.category == category)
    keyword = query.strip()
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(
            or_(
                AdminAuditEvent.actor.ilike(pattern),
                AdminAuditEvent.target.ilike(pattern),
                AdminAuditEvent.action.ilike(pattern),
            )
        )
    if minutes:
        stmt = stmt.where(
            AdminAuditEvent.created_at >= utcnow() - timedelta(minutes=minutes)
        )
    stmt = stmt.limit(min(max(limit, 1), 500))
    rows = await session.scalars(stmt)
    return list(rows)


async def stats(session: AsyncSession) -> dict:
    total = await session.scalar(select(func.count()).select_from(AdminAuditEvent)) or 0
    admin_ops = (
        await session.scalar(
            select(func.count())
            .select_from(AdminAuditEvent)
            .where(AdminAuditEvent.category == "admin")
        )
        or 0
    )
    login_failures = (
        await session.scalar(
            select(func.count())
            .select_from(AdminAuditEvent)
            .where(AdminAuditEvent.category == "login")
        )
        or 0
    )
    return {
        "total": total,
        "admin_ops": admin_ops,
        "login_failures": login_failures,
    }
