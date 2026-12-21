"""接口调用日志：内存环形缓冲 + JSONL 文件持久化，重启不丢。

默认落盘到 data_dir/logs/request-logs.jsonl，最多保留最近 KEEP 条；
刻意不写数据库，避免给每个请求加一次写库。
"""

import json
import os
import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

KEEP = 1000
COMPACT_AT = KEEP * 2
LOG_PREFIXES = ("/api/", "/workspace/api", "/admin/api")

_lock = Lock()
_entries: deque["LogEntry"] = deque(maxlen=KEEP)
_log_path: Path | None = None
_stored_lines = 0


@dataclass
class LogEntry:
    ts: float
    time: str
    method: str
    path: str
    status: int
    duration_ms: int
    username: str
    ip: str
    query: str = ""
    user_agent: str = ""


def should_log(path: str) -> bool:
    return path.startswith(LOG_PREFIXES)


def configure(log_dir: str | Path | None) -> None:
    """指定落盘目录并加载上次运行保留的日志；传 None 关闭持久化。"""
    global _log_path, _stored_lines
    with _lock:
        _entries.clear()
        _stored_lines = 0
        _log_path = None
        if not log_dir:
            return
        path = Path(log_dir) / "request-logs.jsonl"
        _log_path = path
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        loaded: list[LogEntry] = []
        for line in lines:
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                entry = LogEntry(
                    ts=float(data["ts"]),
                    time=str(data["time"]),
                    method=str(data["method"]),
                    path=str(data["path"]),
                    status=int(data["status"]),
                    duration_ms=int(data["duration_ms"]),
                    username=str(data.get("username", "-")),
                    ip=str(data.get("ip", "-")),
                    query=str(data.get("query", "")),
                    user_agent=str(data.get("user_agent", "")),
                )
            except (ValueError, TypeError, KeyError):
                continue
            loaded.append(entry)
        if len(loaded) > KEEP:
            loaded = loaded[-KEEP:]
        _entries.extend(loaded)
        _stored_lines = len(lines)
        if _stored_lines > KEEP:
            _rewrite_locked()


def _append_locked(line: str) -> None:
    global _stored_lines
    if _log_path is None:
        return
    try:
        _log_path.parent.mkdir(parents=True, exist_ok=True)
        with _log_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(line)
        _stored_lines += 1
        if _stored_lines >= COMPACT_AT:
            _rewrite_locked()
    except OSError:
        # 日志落盘失败不影响正常请求
        pass


def _rewrite_locked() -> None:
    global _stored_lines
    if _log_path is None:
        return
    try:
        _log_path.parent.mkdir(parents=True, exist_ok=True)
        temp = _log_path.with_name(_log_path.name + ".tmp")
        with temp.open("w", encoding="utf-8", newline="") as handle:
            for item in _entries:
                handle.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")
        os.replace(temp, _log_path)
    except OSError:
        return
    _stored_lines = len(_entries)


def record(
    *,
    method: str,
    path: str,
    query: str,
    status: int,
    duration_ms: int,
    username: str,
    ip: str,
    user_agent: str = "",
) -> None:
    entry = LogEntry(
        ts=time.time(),
        time=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        method=method,
        path=path,
        status=status,
        duration_ms=duration_ms,
        username=username,
        ip=ip,
        query=query,
        user_agent=user_agent[:200],
    )
    line = json.dumps(asdict(entry), ensure_ascii=False) + "\n"
    with _lock:
        _entries.append(entry)
        _append_locked(line)


def list_entries(
    *,
    limit: int = 200,
    username: str = "",
    path: str = "",
    status: str = "",
    method: str = "",
    minutes: int = 0,
    min_duration_ms: int = 0,
) -> list[dict]:
    items = list(_entries)[::-1]
    if minutes:
        cutoff = time.time() - minutes * 60
        items = [item for item in items if item.ts >= cutoff]
    if username:
        items = [item for item in items if username in item.username]
    if path:
        items = [item for item in items if path in item.path]
    if status:
        if status == "error":
            items = [item for item in items if item.status >= 400]
        else:
            items = [item for item in items if str(item.status).startswith(status)]
    if method:
        items = [item for item in items if item.method == method.upper()]
    if min_duration_ms > 0:
        items = [item for item in items if item.duration_ms >= min_duration_ms]
    return [asdict(item) for item in items[:limit]]


def last_active() -> dict[str, str]:
    """内存日志里每个用户最近一次请求时间，供后台展示「最近活跃」。"""
    latest: dict[str, str] = {}
    for item in _entries:
        if item.username and item.username != "-":
            latest[item.username] = item.time
    return latest


def clear() -> None:
    global _stored_lines
    with _lock:
        _entries.clear()
        _stored_lines = 0
        if _log_path is not None:
            try:
                _log_path.unlink(missing_ok=True)
            except OSError:
                pass


def stats() -> dict:
    """给后台做一个简单的概览：总请求、错误数、平均耗时。"""
    items = list(_entries)
    errors = sum(1 for item in items if item.status >= 400)
    average = round(sum(item.duration_ms for item in items) / len(items)) if items else 0
    return {"total": len(items), "errors": errors, "averageMs": average}


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
