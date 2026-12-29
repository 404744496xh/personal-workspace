"""项目架构生成任务。

任务落 `workspace_jobs`，由 worker 抢占执行；API 只负责入队和查状态。
单机默认在应用进程内跑一个 worker（`WORKER_ENABLED=true`）；多实例部署时
关掉内嵌 worker，单独跑 `python -m app.worker`。
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import Database, isoformat, utcnow
from app.core.errors import ApiError
from app.modules.jobs import service as jobs
from app.modules.jobs.models import Job

KIND = "wiki.generate"

CANCEL_POLL_SECONDS = 1.0


def snapshot(job: Job) -> dict[str, Any]:
    progress = job.progress or {}
    if job.status == "cancelled":
        stage = "已中断"
    else:
        stage = progress.get("stage") or ("排队中" if job.status == "queued" else "准备")
    return {
        "id": job.id,
        "project": job.subject,
        "status": job.status,
        "stage": stage,
        "done": int(progress.get("done") or 0),
        "total": int(progress.get("total") or 0),
        "current": progress.get("current"),
        "pages": list(progress.get("pages") or []),
        "error": job.error or "",
        "startedAt": isoformat(job.created_at) or "",
        "updatedAt": isoformat(job.updated_at) or "",
    }


async def start(
    session: AsyncSession,
    owner: str,
    project: str,
    repo_id: str | None,
    scope: str = "all",
    mode: str = "full",
) -> Job:
    return await jobs.enqueue(
        session,
        owner=owner,
        kind=KIND,
        subject=project,
        payload={"project": project, "repo_id": repo_id, "scope": scope, "mode": mode},
        max_attempts=6,
    )


async def start_retry(
    session: AsyncSession,
    owner: str,
    project: str,
    repo_id: str | None,
    source_job: Job,
    failed_pages: list[dict[str, Any]],
) -> Job:
    conflict = await jobs.active(session, owner, KIND, project)
    if conflict is not None:
        raise ApiError.conflict("已有 Wiki 生成任务进行中，请先中断或等待完成")
    return await jobs.enqueue(
        session,
        owner=owner,
        kind=KIND,
        subject=project,
        payload={
            "project": project,
            "repo_id": repo_id,
            "scope": "all",
            "mode": "retry",
            "source_job_id": source_job.id,
            "retry_pages": [
                {"slug": str(item.get("slug") or ""), "title": str(item.get("title") or "")}
                for item in failed_pages
                if isinstance(item, dict) and item.get("slug")
            ],
        },
        max_attempts=6,
    )


async def get_job(session: AsyncSession, owner: str, job_id: str) -> Job | None:
    job = await jobs.get(session, owner, job_id)
    return job if job is not None and job.kind == KIND else None


async def cancel_job(
    session: AsyncSession, owner: str, project: str, job_id: str
) -> Job | None:
    job = await jobs.get(session, owner, job_id)
    if job is None or job.kind != KIND or job.subject != project:
        return None
    return await jobs.cancel(session, owner, job_id)


async def latest_job(session: AsyncSession, owner: str, project: str) -> Job | None:
    return await jobs.latest(session, owner, KIND, project)


async def run(database: Database, job: Job) -> None:
    """worker 调用：执行一次 Wiki 生成，进度写回任务行。

    取消为跨进程协作式：API 把任务状态改成 cancelled，这里轮询发现后立即取消
    正在运行的生成协程（包括正在等待的 AI 请求），不把任务标记为失败/重试。
    """
    from app.modules.settings import service as settings_service
    from app.modules.wiki import repo_wiki

    payload = job.payload or {}
    owner = job.owner
    project = str(payload.get("project") or job.subject)
    repo_id = payload.get("repo_id")
    scope = str(payload.get("scope") or "all")
    mode = str(payload.get("mode") or "full")
    retry_pages = payload.get("retry_pages")
    if not isinstance(retry_pages, list) or not retry_pages:
        retry_pages = None
    source_job_id = str(payload.get("source_job_id") or "")
    state: dict[str, Any] = {
        "stage": "准备",
        "done": 0,
        "total": 0,
        "current": None,
        "pages": [],
    }

    def progress(stage: str, done: int, total: int, current: str | None) -> None:
        state.update(stage=stage, done=done, total=total, current=current)

    async def flush() -> None:
        while True:
            await asyncio.sleep(1)
            try:
                async with database.sessionmaker() as session:
                    row = await jobs.get(session, owner, job.id)
                    if row is not None and row.status == "running":
                        await jobs.progress(session, row, dict(state))
            except Exception:  # noqa: BLE001 - 进度写失败不终止生成
                pass

    async def execute() -> tuple[list[dict[str, Any]], dict[str, Any]]:
        retry_inventory: dict[str, Any] | None = None
        if retry_pages and source_job_id:
            async with database.sessionmaker() as session:
                source = await jobs.get(session, owner, source_job_id)
            if source is not None and isinstance(source.result, dict):
                raw = source.result.get("inventory")
                if isinstance(raw, dict) and raw:
                    retry_inventory = raw
        capture: dict[str, Any] = {}
        async with database.sessionmaker() as session:
            row = await settings_service.get_settings(session, owner)
            client = settings_service.ai_client_for(row, "wiki", get_settings())
            workdir = Path(get_settings().data_dir) / "wiki-jobs" / job.id
            pages = await repo_wiki.generate(
                session,
                owner,
                project,
                repo_id,
                client,
                progress,
                workdir,
                scope,
                mode,
                resume_after=None if retry_pages else job.created_at,
                retry_pages=retry_pages,
                retry_inventory=retry_inventory,
                capture=capture,
            )
        return pages, capture

    async def save_cancelled() -> None:
        state["stage"] = "已中断"
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None and current.status == "cancelled":
                current.progress = dict(state)
                current.updated_at = utcnow()
                await session.commit()

    cancel_requested = False
    task = asyncio.create_task(execute())

    async def watch_cancel() -> None:
        nonlocal cancel_requested
        while True:
            await asyncio.sleep(CANCEL_POLL_SECONDS)
            try:
                async with database.sessionmaker() as session:
                    current = await jobs.get(session, owner, job.id)
            except Exception:  # noqa: BLE001 - 轮询失败继续重试
                continue
            if current is None or current.status == "cancelled":
                cancel_requested = True
                task.cancel()
                return

    watcher = asyncio.create_task(watch_cancel())
    flusher = asyncio.create_task(flush())
    try:
        try:
            pages, capture = await task
        except asyncio.CancelledError:
            if not cancel_requested:
                raise
            await save_cancelled()
            return
        failed = [item for item in pages if item.get("status") != "done"]
        state["pages"] = pages
        if not pages:
            state["stage"] = "无需更新"
        elif not failed:
            state["stage"] = "完成"
        elif len(failed) == len(pages):
            state["stage"] = "生成失败"
        else:
            state["stage"] = "部分完成"
        error = f"{len(failed)} 个页面生成失败" if failed else ""
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                if current.status == "cancelled":
                    state["stage"] = "已中断"
                    current.progress = dict(state)
                    current.updated_at = utcnow()
                    await session.commit()
                    return
                await jobs.progress(session, current, dict(state))
                result_payload: dict[str, Any] = {"pages": pages}
                # 失败页需要保留本轮规划，之后才能只重试失败页而不跑全量
                if failed:
                    if isinstance(capture.get("inventory"), dict):
                        result_payload["inventory"] = capture["inventory"]
                    if capture.get("revision"):
                        result_payload["revision"] = capture["revision"]
                if failed and len(failed) == len(pages):
                    current.result = result_payload
                    await jobs.fail(session, current, error, retry=False)
                else:
                    await jobs.complete(session, current, result_payload, error=error)
    except Exception as error:  # noqa: BLE001 - 后台任务要把错误变成状态
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                if current.status == "cancelled":
                    state["stage"] = "已中断"
                    current.progress = dict(state)
                    current.updated_at = utcnow()
                    await session.commit()
                    return
                permanent = isinstance(error, ApiError) and error.code == "RETRY_PLAN_MISMATCH"
                await jobs.fail(session, current, str(error), retry=not permanent)
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass
        flusher.cancel()
        try:
            await flusher
        except asyncio.CancelledError:
            pass
