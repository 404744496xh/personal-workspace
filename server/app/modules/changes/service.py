"""变更日志：待办、项目、文档的写入都会追加一条，供前端增量同步。

命令、Skill、Agents、设置不记录，和插件保持一致。
"""

import json
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.modules.changes.models import SyncLog

KEEP = 2000
TRIM_BATCH = 200


def _next_seq(now: datetime, latest: int | None) -> int:
    millis = int(now.timestamp() * 1000)
    return max(millis, (latest or 0) + 1)


async def append_change(
    session: AsyncSession,
    owner: str,
    kind: str,
    name: str,
    *,
    deleted: bool = False,
    payload: dict | None = None,
) -> None:
    latest = await session.scalar(
        select(func.max(SyncLog.seq)).where(SyncLog.owner == owner)
    )
    now = utcnow()
    count = await session.scalar(
        select(func.count()).select_from(SyncLog).where(SyncLog.owner == owner)
    )
    if count and count >= KEEP:
        oldest = (
            await session.scalars(
                select(SyncLog.id)
                .where(SyncLog.owner == owner)
                .order_by(SyncLog.seq.asc())
                .limit(TRIM_BATCH)
            )
        ).all()
        if oldest:
            await session.execute(delete(SyncLog).where(SyncLog.id.in_(oldest)))

    session.add(
        SyncLog(
            seq=_next_seq(now, latest),
            owner=owner,
            type=kind,
            name=name,
            deleted=deleted,
            changed_at=now,
            payload=None if deleted or payload is None else json.dumps(payload, ensure_ascii=False),
        )
    )
    await session.commit()


async def list_changes(
    session: AsyncSession, owner: str, since: int, limit: int
) -> tuple[list[SyncLog], int | None, int | None, bool]:
    conditions = [SyncLog.owner == owner, SyncLog.seq >= since]
    total = await session.scalar(
        select(func.count()).select_from(SyncLog).where(*conditions)
    ) or 0
    items = (
        await session.scalars(
            select(SyncLog)
            .where(*conditions)
            .order_by(SyncLog.seq.asc(), SyncLog.type.asc(), SyncLog.name.asc())
            .limit(limit)
        )
    ).all()
    cursor = await session.scalar(
        select(func.max(SyncLog.seq)).where(SyncLog.owner == owner)
    )
    oldest = await session.scalar(
        select(func.min(SyncLog.seq)).where(SyncLog.owner == owner)
    )
    return list(items), cursor, oldest, total > limit
