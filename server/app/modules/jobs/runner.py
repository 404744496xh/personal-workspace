"""任务分发与 worker 循环。

worker 只负责抢任务和记录结果；具体任务类型在 `dispatch` 里按 kind 分发。
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import time

from app.core.db import Database
from app.modules.jobs import service as jobs
from app.modules.jobs.models import Job

logger = logging.getLogger(__name__)

STALE_RECOVER_SECONDS = 30.0


async def dispatch(database: Database, job: Job) -> None:
    if job.kind == "wiki.generate":
        from app.modules.wiki import jobs as wiki_jobs

        await wiki_jobs.run(database, job)
        return
    if job.kind in {"report.generate", "backup.auto"}:
        from app.modules.jobs import scheduler

        if job.kind == "report.generate":
            await scheduler.run_report_job(database, job)
        else:
            await scheduler.run_backup_job(database, job)
        return
    async with database.sessionmaker() as session:
        row = await jobs.get(session, job.owner, job.id)
        if row is not None and row.status != "cancelled":
            await jobs.fail(session, row, f"未知任务类型：{job.kind}", retry=False)


async def _recover(database: Database) -> None:
    try:
        async with database.sessionmaker() as session:
            await jobs.recover_stale(session)
    except Exception as error:  # noqa: BLE001 - 回收失败不影响 worker 主循环
        logger.warning("回收超时任务失败：%s", error)


async def worker_loop(
    database: Database,
    *,
    poll_seconds: float = 1.0,
    stop: asyncio.Event | None = None,
    once: bool = False,
) -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}"[:64]
    last_recover = 0.0
    while stop is None or not stop.is_set():
        try:
            now = time.monotonic()
            if now - last_recover >= STALE_RECOVER_SECONDS:
                await _recover(database)
                last_recover = now
            async with database.sessionmaker() as session:
                job = await jobs.claim(session, worker_id)
            if job is None:
                if once:
                    return
                await asyncio.sleep(poll_seconds)
                continue
            await dispatch(database, job)
            if once:
                return
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - worker 不能因为单个任务异常退出
            logger.warning("worker 处理任务失败：%s", error)
            if once:
                return
            await asyncio.sleep(poll_seconds)
