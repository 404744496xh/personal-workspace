"""接口调用日志：进程内环形缓冲，只保留最近 1000 条。

刻意不落库：这类日志用于后台排查，重启丢失可以接受，避免给每个请求加一次写库。
"""

import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

KEEP = 1000
LOG_PREFIXES = ("/apis/", "/workspace/api", "/admin/api")


@dataclass
class LogEntry:
    time: str
    method: str
    path: str
    status: int
    duration_ms: int
    username: str
    ip: str
    query: str = ""


_entries: deque[LogEntry] = deque(maxlen=KEEP)


def should_log(path: str) -> bool:
    return path.startswith(LOG_PREFIXES)


def record(
    *,
    method: str,
    path: str,
    query: str,
    status: int,
    duration_ms: int,
    username: str,
    ip: str,
) -> None:
    _entries.append(
        LogEntry(
            time=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            method=method,
            path=path,
            status=status,
            duration_ms=duration_ms,
            username=username,
            ip=ip,
            query=query,
        )
    )


def list_entries(
    *,
    limit: int = 200,
    username: str = "",
    path: str = "",
    status: str = "",
) -> list[dict]:
    items = list(_entries)[::-1]
    if username:
        items = [item for item in items if username in item.username]
    if path:
        items = [item for item in items if path in item.path]
    if status:
        items = [item for item in items if str(item.status).startswith(status)]
    return [asdict(item) for item in items[:limit]]


def clear() -> None:
    _entries.clear()


def stats() -> dict:
    """给后台做一个简单的概览：总请求、错误数、平均耗时。"""
    items = list(_entries)
    errors = sum(1 for item in items if item.status >= 400)
    average = round(sum(item.duration_ms for item in items) / len(items)) if items else 0
    return {"total": len(items), "errors": errors, "averageMs": average}


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
