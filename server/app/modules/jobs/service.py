"""通用异步任务：入队、抢占、心跳、完成/重试。

数据库即队列：worker 用 `FOR UPDATE SKIP LOCKED` 抢占，进程崩溃后靠
`locked_until` 回收。单机可以内嵌 worker，多实例时把 `WORKER_ENABLED=false`
并为每个实例跑独立 worker 进程。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.modules.jobs.models import Job

ACTIVE_STATUSES = ("queued", "running")
LOCK_SECONDS = 60


def new_job_id() -> str:
    return str(uuid4())


async def enqueue(
    session: AsyncSession,
    *,
    owner: str,
    kind: str,
    subject: str = "",
    payload: dict | None = None,
    max_attempts: int = 3,
    dedupe: bool = True,
    dedupe_scope: str = "active",
) -> Job:
    """入队；dedupe_scope=active 只挡进行中任务，any 挡所有历史状态（按天/周期幂等）。"""
    if dedupe:
        conditions = [
            Job.owner == owner,
            Job.kind == kind,
            Job.subject == subject,
        ]
        if dedupe_scope != "any":
            conditions.append(Job.status.in_(ACTIVE_STATUSES))
        existing = await session.scalar(select(Job).where(*conditions))
        if existing is not None:
            return existing
    job = Job(
        id=new_job_id(),
        owner=owner,
        kind=kind,
        subject=subject,
        status="queued",
        payload=payload or {},
        max_attempts=max(1, max_attempts),
        run_at=utcnow(),
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    return job


async def get(session: AsyncSession, owner: str, job_id: str) -> Job | None:
    return await session.scalar(select(Job).where(Job.owner == owner, Job.id == job_id))


async def latest(session: AsyncSession, owner: str, kind: str, subject: str) -> Job | None:
    return await session.scalar(
        select(Job)
        .where(Job.owner == owner, Job.kind == kind, Job.subject == subject)
        .order_by(Job.created_at.desc(), Job.id.desc())
        .limit(1)
    )


async def active(
    session: AsyncSession, owner: str, kind: str, subject: str
) -> Job | None:
    return await session.scalar(
        select(Job).where(
            Job.owner == owner,
            Job.kind == kind,
            Job.subject == subject,
            Job.status.in_(ACTIVE_STATUSES),
        )
    )


def _can_skip_locked(session: AsyncSession) -> bool:
    bind = session.get_bind()
    return bind is not None and bind.dialect.name != "sqlite"


async def claim(
    session: AsyncSession, worker_id: str, *, now: datetime | None = None
) -> Job | None:
    current = now or utcnow()
    stmt = (
        select(Job)
        .where(Job.status == "queued", Job.run_at <= current)
        .order_by(Job.run_at.asc(), Job.created_at.asc())
        .limit(1)
    )
    if _can_skip_locked(session):
        stmt = stmt.with_for_update(skip_locked=True)
    job = await session.scalar(stmt)
    if job is None:
        return None
    job.status = "running"
    job.locked_by = worker_id
    job.locked_until = current + timedelta(seconds=LOCK_SECONDS)
    job.attempts += 1
    job.updated_at = current
    await session.commit()
    await session.refresh(job)
    return job


async def progress(
    session: AsyncSession, job: Job, value: dict, *, now: datetime | None = None
) -> None:
    current = now or utcnow()
    job.progress = value
    job.locked_until = current + timedelta(seconds=LOCK_SECONDS)
    job.updated_at = current
    await session.commit()


async def complete(
    session: AsyncSession,
    job: Job,
    result: dict | None = None,
    *,
    error: str = "",
) -> None:
    job.status = "done"
    job.result = result or {}
    job.error = error[:2000]
    job.locked_by = None
    job.locked_until = None
    job.updated_at = utcnow()
    await session.commit()


async def cancel(session: AsyncSession, owner: str, job_id: str) -> Job | None:
    """标记任务为已中断；排队中的任务不再被抢占，运行中的任务由执行方轮询后停止。"""
    job = await get(session, owner, job_id)
    if job is None:
        return None
    if job.status not in ACTIVE_STATUSES:
        return job
    job.status = "cancelled"
    job.locked_by = None
    job.locked_until = None
    job.updated_at = utcnow()
    await session.commit()
    await session.refresh(job)
    return job


async def fail(session: AsyncSession, job: Job, error: str, *, retry: bool = True) -> None:
    job.error = (error or "未知错误")[:2000]
    job.updated_at = utcnow()
    if retry and job.attempts < job.max_attempts:
        delay = min(60, 2**job.attempts)
        job.status = "queued"
        job.run_at = utcnow() + timedelta(seconds=delay)
        job.locked_by = None
        job.locked_until = None
    else:
        job.status = "failed"
        job.locked_by = None
        job.locked_until = None
    await session.commit()


async def recover_stale(session: AsyncSession, *, now: datetime | None = None) -> int:
    """回收心跳过期的 running 任务；worker 启动时调用。"""
    current = now or utcnow()
    rows = list(
        await session.scalars(
            select(Job).where(
                Job.status == "running",
                Job.locked_until.is_not(None),
                Job.locked_until < current,
            )
        )
    )
    for job in rows:
        if job.attempts < job.max_attempts:
            job.status = "queued"
            job.run_at = current
        else:
            job.status = "failed"
            job.error = job.error or "worker 心跳超时"
        job.locked_by = None
        job.locked_until = None
        job.updated_at = current
    if rows:
        await session.commit()
    return len(rows)
