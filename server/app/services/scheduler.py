"""自动报告：按用户设置的时间生成周报 / 月报 / 年终总结并落成文档。

APScheduler 只在单进程里跑一份；部署约定用 uvicorn --workers 1。
"""

from datetime import date, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db import Database
from app.models.note import Note
from app.services import report, settings
from app.services.notes import save_report_note

_last_run: dict[str, str] = {}


def _last_day(value: date) -> int:
    first_of_next = date(value.year + (value.month == 12), value.month % 12 + 1, 1)
    return (first_of_next - timedelta(days=1)).day


def _period(kind: str, today: date) -> tuple[date, date]:
    if kind == "weekly":
        return today - timedelta(days=today.isoweekday() - 1), today
    if kind == "monthly":
        return today.replace(day=1), today
    return today.replace(month=1, day=1), today


def _matched(row: dict, kind: str, now: datetime) -> bool:
    if not row[f"{kind}_enabled"]:
        return False
    if now.strftime("%H:%M") != row[f"{kind}_time"]:
        return False
    if kind == "weekly":
        return now.isoweekday() == row["weekly_day"]
    if kind == "monthly":
        day = row["monthly_day"] or _last_day(now.date())
        return now.day == day
    return now.month == row["yearly_month"] and now.day == row["yearly_day"]


async def tick(database: Database) -> None:
    now = datetime.now()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    async with database.sessionmaker() as session:
        rows = await settings.auto_settings(session)

    for row in rows:
        for kind in ("weekly", "monthly", "yearly"):
            key = f"{row['owner']}:{kind}"
            if _last_run.get(key) == stamp or not _matched(row, kind, now):
                continue
            start, end = _period(kind, now.date())
            try:
                await _generate_and_save(database, row["owner"], kind, start, end)
            except Exception:  # noqa: BLE001 - 后台任务不能因为一次失败退出
                continue
            _last_run[key] = stamp


async def _generate_and_save(
    database: Database, owner: str, kind: str, start: date, end: date
) -> None:
    view = {"weekly": "week", "monthly": "month", "yearly": "year"}[kind]
    async with database.sessionmaker() as session:
        title = report.title_of(view, start, end)
        existing = await session.scalar(
            select(Note).where(Note.owner == owner, Note.title == title)
        )
        if existing is not None and existing.updated_at.date() == date.today():
            return
        result = await report.generate(
            session, owner, view, start.isoformat(), end.isoformat()
        )
        await save_report_note(session, owner, result.title, result.content, result.todo)


def start(database: Database) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(tick, "interval", minutes=1, args=[database], id="auto-report")
    scheduler.start()
    return scheduler
