"""进程内指标：请求量、状态码、耗时，按 Prometheus 文本格式输出。

单实例本地服务够用；多实例时应换成 Prometheus client / OpenTelemetry，
并把指标推到集中存储。这里不引入额外依赖。
"""

from __future__ import annotations

from collections import defaultdict
from threading import Lock

_lock = Lock()
_requests: dict[tuple[str, str, int], int] = defaultdict(int)
_durations: dict[tuple[str, str], tuple[int, float]] = {}


def reset() -> None:
    with _lock:
        _requests.clear()
        _durations.clear()


def record(method: str, route: str, status: int, seconds: float) -> None:
    method = method.upper()
    route = route or "-"
    with _lock:
        _requests[(method, route, status)] += 1
        count, total = _durations.get((method, route), (0, 0.0))
        _durations[(method, route)] = (count + 1, total + max(0.0, seconds))


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render() -> str:
    with _lock:
        requests = dict(_requests)
        durations = dict(_durations)
    lines = [
        "# HELP workspace_requests_total HTTP requests by method, route and status.",
        "# TYPE workspace_requests_total counter",
    ]
    for (method, route, status), count in sorted(requests.items()):
        labels = f'method="{_escape(method)}",route="{_escape(route)}",status="{status}"'
        lines.append(f"workspace_requests_total{{{labels}}} {count}")
    lines.extend(
        [
            "# HELP workspace_request_duration_seconds_sum Total request time.",
            "# TYPE workspace_request_duration_seconds_sum counter",
            "# HELP workspace_request_duration_seconds_count Request count for duration.",
            "# TYPE workspace_request_duration_seconds_count counter",
        ]
    )
    for (method, route), (count, total) in sorted(durations.items()):
        labels = f'method="{_escape(method)}",route="{_escape(route)}"'
        lines.append(f"workspace_request_duration_seconds_sum{{{labels}}} {total:.6f}")
        lines.append(f"workspace_request_duration_seconds_count{{{labels}}} {count}")
    return "\n".join(lines) + "\n"
