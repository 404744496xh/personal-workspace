"""自动报告/自动备份调度：到点把任务写入 workspace_jobs。

和插件一致：到点后当天内允许补跑；每人每天只生成一种（周报优先于月报、月报优先于年报）；
失败也记为当天已处理，不再重试。任务按周期/日期做幂等 subject，任一实例入队过一次就不会重复；
入队时用 PostgreSQL advisory lock 串行化，多实例可以同时跑调度器。
"""

import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy import text as sql_text

from app.core.config import get_settings
from app.core.db import Database
from app.core.object_store import build_attachment_store
from app.core.storage import Storage
from app.modules.backup import service as backup
from app.modules.jobs import service as jobs
from app.modules.notes.models import Note
from app.modules.notes.service import save_report_note
from app.modules.reports import service as report
from app.modules.settings import service as settings
from app.modules.todos import service as todos

logger = logging.getLogger(__name__)

SCHEDULER_LOCK_KEY = 20261215


@asynccontextmanager
async def _scheduler_lock(database: Database):
    """PostgreSQL 会话级 advisory lock；SQLite 测试环境直接放行。"""
    if database.engine.dialect.name != "postgresql":
        yield True
        return
    async with database.engine.connect() as connection:
        acquired = bool(
            (
                await connection.execute(
                    sql_text("select pg_try_advisory_lock(:key)"),
                    {"key": SCHEDULER_LOCK_KEY},
                )
            ).scalar()
        )
        if not acquired:
            yield False
            return
        try:
            yield True
        finally:
            await connection.execute(
                sql_text("select pg_advisory_unlock(:key)"),
                {"key": SCHEDULER_LOCK_KEY},
            )


def _last_day(value: date) -> int:
    first_of_next = date(value.year + (value.month == 12), value.month % 12 + 1, 1)
    return (first_of_next - timedelta(days=1)).day


def _days_in_month(year: int, month: int) -> int:
    return _last_day(date(year, month, 1))


def _last_workday(year: int, month: int) -> int:
    """当月最后一个工作日（周一至周五；不含法定节假日）。"""
    day = date(year, month, _last_day(date(year, month, 1)))
    while day.isoweekday() > 5:
        day -= timedelta(days=1)
    return day.day


def _monthly_day(row: dict, year: int, month: int) -> int:
    last_day = _last_day(date(year, month, 1))
    configured = int(row.get("monthly_day") or 0)
    if configured == -1:
        return _last_workday(year, month)
    return min(configured or last_day, last_day)


def _normalize_time(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return "18:00"
    parts = text.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        return "18:00"
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return "18:00"
    return f"{hour:02d}:{minute:02d}"


def _due(clock: str, scheduled: str) -> bool:
    """到点后当天内允许补跑，避免重启错过精确分钟。"""
    return clock >= scheduled


def _match(row: dict, today: date, clock: str) -> tuple[str, date, date] | None:
    """按周报 → 月报 → 年报顺序返回第一个命中的类型。"""
    if row["weekly_enabled"] and today.isoweekday() == row["weekly_day"]:
        if _due(clock, _normalize_time(row["weekly_time"])):
            start = today - timedelta(days=today.isoweekday() - 1)
            return "week", start, start + timedelta(days=6)

    monthly_day = _monthly_day(row, today.year, today.month)
    if row["monthly_enabled"] and today.day == monthly_day:
        if _due(clock, _normalize_time(row["monthly_time"])):
            return "month", today.replace(day=1), today.replace(day=_last_day(today))

    yearly_month = row["yearly_month"] or 12
    yearly_day = min(row["yearly_day"] or 31, _days_in_month(today.year, yearly_month))
    if row["yearly_enabled"] and today.month == yearly_month and today.day == yearly_day:
        if _due(clock, _normalize_time(row["yearly_time"])):
            return "year", date(today.year, 1, 1), date(today.year, 12, 31)
    return None


def _at(value: date, clock: str) -> datetime:
    hour, minute = (int(part) for part in _normalize_time(clock).split(":"))
    return datetime(value.year, value.month, value.day, hour, minute)


def _next_weekly(row: dict, now: datetime) -> datetime:
    today = now.date()
    days_ahead = (row["weekly_day"] - today.isoweekday()) % 7
    candidate = _at(today + timedelta(days=days_ahead), row["weekly_time"])
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


def _next_monthly(row: dict, now: datetime) -> datetime:
    year, month = now.year, now.month
    for _ in range(2):
        day = _monthly_day(row, year, month)
        candidate = _at(date(year, month, day), row["monthly_time"])
        if candidate > now:
            return candidate
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return candidate


def _next_yearly(row: dict, now: datetime) -> datetime:
    month = row["yearly_month"] or 12
    candidate = now
    for year in (now.year, now.year + 1):
        day = min(row["yearly_day"] or 31, _days_in_month(year, month))
        candidate = _at(date(year, month, day), row["yearly_time"])
        if candidate > now:
            return candidate
    return candidate


def next_report_time(row: dict, now: datetime) -> datetime | None:
    """按用户配置算下一次自动报告时间（严格晚于 now）。"""
    candidates: list[datetime] = []
    if row["weekly_enabled"]:
        candidates.append(_next_weekly(row, now))
    if row["monthly_enabled"]:
        candidates.append(_next_monthly(row, now))
    if row["yearly_enabled"]:
        candidates.append(_next_yearly(row, now))
    return min(candidates) if candidates else None


def next_backup_time(row: dict, now: datetime) -> datetime:
    candidate = _at(now.date(), row["time"])
    if candidate <= now:
        candidate = _at(now.date() + timedelta(days=1), row["time"])
    return candidate


async def tick(
    database: Database,
    data_dir: str | Path | None = None,
    now_value: datetime | None = None,
) -> None:
    now = now_value or datetime.now()
    clock = now.strftime("%H:%M")
    today = now.date()
    async with database.sessionmaker() as session:
        rows = await settings.auto_settings(session)
        backup_rows = await settings.auto_backup_settings(session)

    async with _scheduler_lock(database) as acquired:
        if not acquired:
            return

        for row in rows:
            matched = _match(row, today, clock)
            if matched is None:
                continue
            view, start, end = matched
            subject = f"{view}:{start.isoformat()}:{end.isoformat()}"
            async with database.sessionmaker() as session:
                job = await jobs.enqueue(
                    session,
                    owner=row["owner"],
                    kind="report.generate",
                    subject=subject,
                    payload={
                        "view": view,
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                    },
                    max_attempts=1,
                    dedupe_scope="any",
                )
            logger.info(
                "自动报告已入队：owner=%s view=%s period=%s~%s job=%s",
                row["owner"],
                view,
                start,
                end,
                job.id,
            )

        storage_dir = str(Path(data_dir) if data_dir else get_settings().data_dir)
        for row in backup_rows:
            scheduled = _normalize_time(row["time"])
            if not _due(clock, scheduled):
                continue
            async with database.sessionmaker() as session:
                job = await jobs.enqueue(
                    session,
                    owner=row["owner"],
                    kind="backup.auto",
                    subject=today.isoformat(),
                    payload={"keep": row["keep"], "data_dir": storage_dir},
                    max_attempts=1,
                    dedupe_scope="any",
                )
            logger.info("自动备份已入队：owner=%s date=%s job=%s", row["owner"], today, job.id)


async def _generate_and_save(
    database: Database, owner: str, view: str, start: date, end: date
) -> None:
    async with database.sessionmaker() as session:
        title = report.title_of(view, start, end)
        existing = await session.scalar(
            select(Note).where(Note.owner == owner, Note.title == title)
        )
        if (
            existing is not None
            and report._local_date(existing.updated_at) == date.today()
        ):
            # 用户当天已经手动改过同名报告，不覆盖
            return
        result = await report.generate(session, owner, view, start.isoformat(), end.isoformat())
        await save_report_note(session, owner, result.title, result.content, result.todo)
        if result.todo:
            await todos.complete_todo(session, owner, result.todo)


async def run_report_job(database: Database, job) -> None:
    payload = job.payload or {}
    owner = job.owner
    try:
        view = str(payload.get("view") or "")
        if view not in {"week", "month", "year"}:
            raise ValueError(f"未知报告类型：{view}")
        start = date.fromisoformat(str(payload.get("start")))
        end = date.fromisoformat(str(payload.get("end")))
        await _generate_and_save(database, owner, view, start, end)
        logger.info("自动报告已生成：owner=%s view=%s period=%s~%s", owner, view, start, end)
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                await jobs.complete(session, current, {"view": view})
    except Exception as error:  # noqa: BLE001 - 任务失败要写回任务行
        logger.warning("自动报告生成失败：owner=%s error=%s", owner, error)
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                await jobs.fail(session, current, str(error), retry=False)


async def run_backup_job(database: Database, job) -> None:
    payload = job.payload or {}
    owner = job.owner
    data_dir = str(payload.get("data_dir") or get_settings().data_dir)
    keep = int(payload.get("keep") or 7)
    storage = Storage(data_dir)
    store = build_attachment_store(get_settings(), storage)
    try:
        async with database.sessionmaker() as session:
            snapshot = await backup.create_snapshot(session, owner, storage, "AUTO", store)
            removed = await backup.prune_auto_snapshots(session, owner, storage, keep)
        logger.info(
            "自动备份已生成：owner=%s name=%s size=%s pruned=%s",
            owner,
            snapshot.name,
            snapshot.size,
            removed,
        )
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                await jobs.complete(
                    session,
                    current,
                    {"name": snapshot.name, "size": snapshot.size, "pruned": removed},
                )
    except Exception as error:  # noqa: BLE001 - 任务失败要写回任务行
        logger.warning("自动备份失败：owner=%s error=%s", owner, error)
        async with database.sessionmaker() as session:
            current = await jobs.get(session, owner, job.id)
            if current is not None:
                await jobs.fail(session, current, str(error), retry=False)


def start(database: Database, data_dir: str | Path | None = None) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(tick, "interval", minutes=1, args=[database, data_dir], id="auto-report")
    scheduler.start()
    logger.info("自动报告调度已启动：每分钟检查一次，到点后当天内补跑")
    return scheduler
