"""管理后台系统状态：数据库连通、数据目录占用、调度器与下次任务时间。"""

import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core import server_settings
from app.modules.jobs import scheduler as scheduler_service
from app.modules.settings import service as settings_service


async def _database_status(db) -> dict:
    backend = db.engine.url.get_backend_name()
    started = time.perf_counter()
    try:
        async with db.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        return {
            "connected": False,
            "backend": backend,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error": str(error)[:200],
        }
    return {
        "connected": True,
        "backend": backend,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "error": None,
    }


def _data_dir_status(data_dir: str) -> dict:
    root = Path(data_dir)
    used = 0
    if root.exists():
        for dirpath, _, filenames in os.walk(root):
            for filename in filenames:
                try:
                    used += (Path(dirpath) / filename).stat().st_size
                except OSError:
                    continue
    anchor = root if root.exists() else root.parent if root.parent.exists() else Path(".")
    usage = shutil.disk_usage(anchor)
    return {
        "path": str(root.resolve()),
        "used_bytes": used,
        "disk_free_bytes": usage.free,
        "disk_total_bytes": usage.total,
    }


async def _scheduler_status(app) -> dict:
    settings = app.state.settings
    enabled = bool(settings.auto_report_enabled)
    running = bool(getattr(app.state, "scheduler", None) and app.state.scheduler.running)
    report_users = 0
    backup_users = 0
    next_report = None
    next_backup = None
    try:
        async with app.state.db.sessionmaker() as session:
            report_rows = await settings_service.auto_settings(session)
            backup_rows = await settings_service.auto_backup_settings(session)
        report_users = len(report_rows)
        backup_users = len(backup_rows)
        if enabled:
            now = datetime.now()
            report_times = [
                value
                for row in report_rows
                if (value := scheduler_service.next_report_time(row, now)) is not None
            ]
            backup_times = [
                scheduler_service.next_backup_time(row, now) for row in backup_rows
            ]
            if report_times:
                next_report = min(report_times).isoformat(timespec="seconds")
            if backup_times:
                next_backup = min(backup_times).isoformat(timespec="seconds")
    except SQLAlchemyError:
        running = False
    return {
        "enabled": enabled,
        "running": running,
        "report_users": report_users,
        "backup_users": backup_users,
        "next_report_at": next_report,
        "next_backup_at": next_backup,
    }


async def snapshot(app) -> dict:
    settings = app.state.settings
    db_status = await _database_status(app.state.db)
    scheduler_status = await _scheduler_status(app)
    started_at = getattr(app.state, "started_at", None) or time.time()
    return {
        "status": "ok" if db_status["connected"] else "degraded",
        "version": app.version,
        "uptime_seconds": int(max(0, time.time() - started_at)),
        "database": db_status,
        "data_dir": _data_dir_status(settings.data_dir),
        "scheduler": scheduler_status,
        "registration_enabled": server_settings.registration_enabled(settings),
    }
