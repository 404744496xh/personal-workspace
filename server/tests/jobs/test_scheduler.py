from datetime import date, datetime

from sqlalchemy import select

from app.modules.jobs import scheduler
from app.modules.jobs.models import Job
from tests.helpers import PREFIX, todo_payload


def _row(**overrides) -> dict:
    row = {
        "owner": "tester",
        "weekly_enabled": False,
        "weekly_day": 5,
        "weekly_time": "18:00",
        "monthly_enabled": False,
        "monthly_day": 0,
        "monthly_time": "18:00",
        "yearly_enabled": False,
        "yearly_month": 12,
        "yearly_day": 31,
        "yearly_time": "18:00",
    }
    row.update(overrides)
    return row


def test_weekly_period_covers_monday_to_sunday():
    row = _row(weekly_enabled=True, weekly_day=1, weekly_time="18:00")
    # 2026-12-14 是周一
    assert scheduler._match(row, date(2026, 12, 14), "17:59") is None
    matched = scheduler._match(row, date(2026, 12, 14), "18:00")
    assert matched == ("week", date(2026, 12, 14), date(2026, 12, 20))


def test_due_allows_late_retry_same_day():
    row = _row(weekly_enabled=True, weekly_day=1, weekly_time="09:00")
    assert scheduler._match(row, date(2026, 12, 14), "15:30") is not None


def test_monthly_day_clamps_to_month_end():
    row = _row(monthly_enabled=True, monthly_day=31, monthly_time="18:00")
    matched = scheduler._match(row, date(2026, 11, 30), "18:00")
    assert matched == ("month", date(2026, 11, 1), date(2026, 11, 30))
    # 12 月有 31 天，30 号不该触发
    assert scheduler._match(row, date(2026, 12, 30), "18:00") is None


def test_monthly_day_zero_means_month_end():
    row = _row(monthly_enabled=True, monthly_day=0, monthly_time="18:00")
    assert scheduler._match(row, date(2026, 2, 28), "18:00") is not None


def test_monthly_last_workday_skips_weekend():
    row = _row(monthly_enabled=True, monthly_day=-1, monthly_time="18:00")
    # 2026-01-31 是周六，最后一个工作日是 1 月 30 日周五
    assert scheduler._match(row, date(2026, 1, 31), "18:00") is None
    assert scheduler._match(row, date(2026, 1, 30), "18:00") == (
        "month",
        date(2026, 1, 1),
        date(2026, 1, 31),
    )
    assert scheduler.next_report_time(row, datetime(2026, 1, 1, 10, 0)) == datetime(
        2026, 1, 30, 18, 0
    )
    # 2026-05-31 是周日，最后一个工作日是 5 月 29 日周五
    assert scheduler._match(row, date(2026, 5, 31), "18:00") is None
    assert scheduler._match(row, date(2026, 5, 29), "18:00") is not None
    # 2026-12-31 是周四，最后一天本身是工作日
    assert scheduler._match(row, date(2026, 12, 31), "18:00") is not None


async def test_monthly_last_workday_setting_roundtrip(client):
    saved = await client.put("/workspace/api/settings", json={"autoMonthlyDay": -1})
    assert saved.status_code == 200
    assert saved.json()["autoMonthlyDay"] == -1


def test_yearly_day_clamps_to_month_end():
    row = _row(yearly_enabled=True, yearly_month=2, yearly_day=31, yearly_time="18:00")
    assert scheduler._match(row, date(2026, 2, 28), "18:00") is not None
    assert scheduler._match(row, date(2026, 2, 27), "18:00") is None


def test_weekly_wins_when_several_kinds_match():
    row = _row(
        weekly_enabled=True,
        weekly_day=1,
        weekly_time="18:00",
        monthly_enabled=True,
        monthly_day=1,
        monthly_time="18:00",
        yearly_enabled=True,
        yearly_month=6,
        yearly_day=1,
        yearly_time="18:00",
    )
    # 2026-06-01 是周一，同时命中周报、月报和年报
    matched = scheduler._match(row, date(2026, 6, 1), "18:00")
    assert matched is not None and matched[0] == "week"


def test_time_normalization_falls_back_to_default():
    assert scheduler._normalize_time("") == "18:00"
    assert scheduler._normalize_time("9:5") == "09:05"
    assert scheduler._normalize_time("25:00") == "18:00"
    assert scheduler._normalize_time("abc") == "18:00"


def test_next_report_time_weekly_monthly_yearly():
    now = datetime(2026, 12, 15, 10, 0)
    weekly = _row(weekly_enabled=True, weekly_day=5, weekly_time="18:00")
    assert scheduler.next_report_time(weekly, now) == datetime(2026, 12, 18, 18, 0)
    assert scheduler.next_report_time(weekly, datetime(2026, 12, 18, 19, 0)) == datetime(
        2026, 12, 25, 18, 0
    )

    monthly = _row(monthly_enabled=True, monthly_day=0, monthly_time="09:00")
    assert scheduler.next_report_time(monthly, now) == datetime(2026, 12, 31, 9, 0)
    assert scheduler.next_report_time(monthly, datetime(2026, 12, 31, 10, 0)) == datetime(
        2027, 1, 31, 9, 0
    )

    yearly = _row(yearly_enabled=True, yearly_month=2, yearly_day=31, yearly_time="18:00")
    assert scheduler.next_report_time(yearly, now) == datetime(2027, 2, 28, 18, 0)
    assert scheduler.next_report_time(_row(), now) is None


def test_next_backup_time_rolls_to_tomorrow():
    assert scheduler.next_backup_time({"time": "09:00"}, datetime(2026, 12, 15, 8, 59)) == datetime(
        2026, 12, 15, 9, 0
    )
    assert scheduler.next_backup_time({"time": "09:00"}, datetime(2026, 12, 15, 9, 0)) == datetime(
        2026, 12, 16, 9, 0
    )


async def test_tick_enqueues_report_once_per_period(client, app):
    saved = await client.put(
        "/workspace/api/settings",
        json={
            "autoWeeklyEnabled": True,
            "autoWeeklyDay": 1,
            "autoWeeklyTime": "09:00",
        },
    )
    assert saved.status_code == 200
    # 2026-12-14 是周一
    await scheduler.tick(app.state.db, None, datetime(2026, 12, 14, 9, 0))
    await scheduler.tick(app.state.db, None, datetime(2026, 12, 14, 10, 0))
    async with app.state.db.sessionmaker() as session:
        rows = list(
            await session.scalars(
                select(Job).where(Job.owner == "tester", Job.kind == "report.generate")
            )
        )
    assert len(rows) == 1
    assert rows[0].subject == "week:2026-12-14:2026-12-20"
    assert rows[0].status == "queued"


async def test_run_report_job_creates_note(app, client, monkeypatch):
    from types import SimpleNamespace

    from app.modules.jobs import service as jobs

    content = "# 周报\n\n内容"

    async def fake_generate(session, owner, view, start, end):
        return SimpleNamespace(
            title="2026-12-14 ~ 2026-12-20 工作周报",
            content=content,
            todo="",
        )

    monkeypatch.setattr(scheduler.report, "generate", fake_generate)
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="report.generate",
            subject="week:2026-12-14:2026-12-20",
            payload={
                "view": "week",
                "start": "2026-12-14",
                "end": "2026-12-20",
            },
            max_attempts=1,
        )
    await scheduler.run_report_job(app.state.db, job)
    async with app.state.db.sessionmaker() as session:
        row = await jobs.get(session, "tester", job.id)
        assert row is not None and row.status == "done"
        assert row.result.get("view") == "week"

    # 同名报告再次生成时原地更新，也要写一条变更日志
    from app.modules.notes import service as notes_service

    async with app.state.db.sessionmaker() as session:
        await notes_service.save_report_note(
            session, "tester", "2026-12-14 ~ 2026-12-20 工作周报", "# 周报\n\n新内容", ""
        )
    changes = (await client.get(f"{PREFIX}/changes")).json()["changes"]
    note_changes = [item for item in changes if item["kind"] == "note"]
    assert len(note_changes) == 2
    assert note_changes[-1]["payload"]["content"] == "# 周报\n\n新内容"


async def test_run_report_job_completes_linked_todo(app, client, monkeypatch):
    from types import SimpleNamespace

    from app.modules.jobs import service as jobs
    from app.modules.todos.models import Todo

    created = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(
            title="写周报",
            recurrence="WEEKLY",
            dueDate=date.today().isoformat(),
        ),
    )
    assert created.status_code == 200
    todo_name = created.json()["name"]

    async def fake_generate(session, owner, view, start, end):
        return SimpleNamespace(
            title="2026-12-14 ~ 2026-12-20 工作周报",
            content="# 周报\n\n内容",
            todo=todo_name,
        )

    monkeypatch.setattr(scheduler.report, "generate", fake_generate)
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="report.generate",
            subject="week:2026-12-14:2026-12-20",
            payload={"view": "week", "start": "2026-12-14", "end": "2026-12-20"},
            max_attempts=1,
        )
    await scheduler.run_report_job(app.state.db, job)
    async with app.state.db.sessionmaker() as session:
        todo = await session.scalar(select(Todo).where(Todo.name == todo_name))
        assert todo is not None
        assert todo.completed is True
        assert todo.completed_at is not None
        # 循环待办完成后自动生成下一周期
        next_occurrences = list(
            await session.scalars(
                select(Todo).where(
                    Todo.series_id == todo.series_id,
                    Todo.name != todo_name,
                )
            )
        )
        assert len(next_occurrences) == 1
        assert next_occurrences[0].completed is False


async def test_run_report_job_keeps_unlinked_todo_untouched(app, monkeypatch):
    from types import SimpleNamespace

    from app.modules.jobs import service as jobs

    async def fake_generate(session, owner, view, start, end):
        return SimpleNamespace(
            title="2026-12-14 ~ 2026-12-20 工作周报",
            content="# 周报\n\n内容",
            todo="missing-todo",
        )

    monkeypatch.setattr(scheduler.report, "generate", fake_generate)
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="report.generate",
            subject="week:2026-12-14:2026-12-20",
            payload={"view": "week", "start": "2026-12-14", "end": "2026-12-20"},
            max_attempts=1,
        )
    await scheduler.run_report_job(app.state.db, job)
    async with app.state.db.sessionmaker() as session:
        row = await jobs.get(session, "tester", job.id)
        assert row is not None and row.status == "done"

