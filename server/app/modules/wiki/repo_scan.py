"""本地仓库扫描：给架构生成准备文件清单和带行号的源码片段。

只读、有预算上限；不做任何推断，推断交给模型。
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import get_settings
from app.shared.executables import find_executable

MAX_FILES = 4000
MAX_FILE_BYTES = 120_000
MAX_LINE_CHARS = 400
DEFAULT_LINES = 320
IGNORE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "dist",
    "build",
    "out",
    "target",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
    ".next",
    ".nuxt",
    "vendor",
    "Pods",
    ".gradle",
    ".idea",
    ".vscode",
    ".archify",
}
IGNORE_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svgz", ".bmp",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".wav", ".mp4", ".webm", ".mov",
    ".zip", ".gz", ".tgz", ".7z", ".rar", ".jar", ".war", ".class", ".exe",
    ".dll", ".so", ".dylib", ".pyc", ".pdf", ".xlsx", ".docx",
}
MANIFESTS = (
    "package.json", "pnpm-workspace.yaml", "pyproject.toml", "requirements.txt",
    "build.gradle", "build.gradle.kts", "settings.gradle", "pom.xml", "go.mod",
    "Cargo.toml", "composer.json", "Gemfile", "mix.exs", "deno.json",
)
ENTRY_NAMES = {
    "main.py", "app.py", "server.py", "manage.py", "wsgi.py", "asgi.py",
    "index.ts", "index.js", "main.ts", "main.js", "app.ts", "app.vue",
    "Program.cs", "main.go", "main.rs", "Application.java",
}
ROUTE_HINTS = ("route", "routes", "router", "controller", "controllers", "api", "endpoint", "endpoints", "urls", "views")
MODEL_HINTS = ("model", "models", "schema", "schemas", "entity", "entities", "domain", "migration", "migrations", "choices", "status")
JOB_HINTS = ("task", "tasks", "reminder", "reminders", "signal", "signals", "celery", "schedule", "scheduler", "jobs", "worker")
NOTIFY_HINTS = ("notify", "notification", "message", "wechat", "wecom", "mail", "sms", "push")
CONFIG_HINTS = ("config", "settings", "dockerfile", "docker-compose", "compose", "nginx", "deploy", "ci", "env.example")


@dataclass
class RepoSnapshot:
    root: Path
    revision: str = ""
    origin: str = ""
    dirty: bool = False
    files: list[str] = field(default_factory=list)
    excerpts: dict[str, str] = field(default_factory=dict)
    stack_hints: list[str] = field(default_factory=list)

    @property
    def line_counts(self) -> dict[str, int]:
        """每个已读文件的行数，用于校验 sources 的 endLine。"""
        counts: dict[str, int] = {}
        for path in self.excerpts:
            counts[path] = self._line_count(path)
        return counts

    def _line_count(self, rel: str) -> int:
        try:
            text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return 0
        return len(text.splitlines())


def _which_node() -> str:
    configured = get_settings().node_binary
    return find_executable("node", configured) or configured.strip() or "node"


def _git_executable() -> str:
    return find_executable("git", get_settings().git_binary) or ""


def _git(root: Path, *args: str) -> str:
    git = _git_executable()
    if not git:
        return ""
    try:
        result = subprocess.run(
            [git, "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def is_git_repo(root: Path) -> bool:
    return (root / ".git").exists()


def current_revision(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD")[:40]


def working_tree_dirty(root: Path) -> bool:
    return bool(_git(root, "status", "--short"))


def diff_changed_files(root: Path, base: str, head: str = "HEAD") -> list[str] | None:
    """返回 base..head 之间变更的文件路径；无法比较（如基线提交不存在）时返回 None。"""
    git = _git_executable()
    if not git:
        return None
    try:
        result = subprocess.run(
            [git, "-C", str(root), "diff", "--name-only", base, head],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    seen: list[str] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        if rel and rel not in seen:
            seen.append(rel)
    return seen


def resolve_repo_dir(raw: str) -> Path:
    text = (raw or "").strip()
    if not text:
        raise ValueError("项目没有配置本地仓库路径")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise ValueError("本地仓库路径必须是绝对路径")
    path = path.resolve()
    if not path.is_dir():
        raise ValueError(f"本地仓库路径不存在或不是目录：{path}")
    return path


def list_files(root: Path) -> list[str]:
    if (root / ".git").exists():
        tracked = _git(root, "ls-files")
        if tracked:
            return [line for line in tracked.splitlines() if line.strip()][:MAX_FILES]
    files: list[str] = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [item for item in dirs if item not in IGNORE_DIRS and not item.startswith(".git")]
        for name in names:
            rel = (Path(base) / name).relative_to(root).as_posix()
            if _is_ignored(rel):
                continue
            files.append(rel)
            if len(files) >= MAX_FILES:
                return files
    return files


def _is_ignored(rel: str) -> bool:
    path = rel.lower()
    if Path(path).suffix in IGNORE_SUFFIXES:
        return True
    parts = path.split("/")
    return any(part in IGNORE_DIRS for part in parts[:-1])


OPS_FILE_NAMES = {"tasks.py", "celery.py", "notify.py", "reminders.py", "signals.py"}


def is_ops_file(rel: str) -> bool:
    """定时任务、调度配置与通知实现：生成通知/任务表时必须能看到。"""
    name = Path(rel).name.lower()
    low = rel.lower()
    return (
        name in OPS_FILE_NAMES
        or "settings/" in low
        or low.startswith("settings/")
        or name in {"settings.py", "base.py"}
    )


def ops_excerpts(excerpts: dict[str, str]) -> dict[str, str]:
    """把调度/任务/通知源码按阅读优先级排好：配置 → celery → tasks → 提醒 → 通知 → signals。"""

    def order(rel: str) -> tuple[int, str]:
        name = Path(rel).name.lower()
        low = rel.lower()
        if "settings/" in low or low.startswith("settings/") or name in {"settings.py", "base.py"}:
            return 0, low
        if name == "celery.py":
            return 1, low
        if name == "tasks.py":
            return 2, low
        if name == "reminders.py":
            return 3, low
        if name == "notify.py":
            return 4, low
        if name == "signals.py":
            return 5, low
        return 6, low

    picked = [(rel, text) for rel, text in excerpts.items() if is_ops_file(rel)]
    picked.sort(key=lambda item: order(item[0]))
    return dict(picked)


def _score(rel: str) -> int:
    name = Path(rel).name.lower()
    path = rel.lower()
    score = 0
    if name in MANIFESTS:
        score += 100
    if name in ENTRY_NAMES:
        score += 90
    if any(hint in path for hint in ROUTE_HINTS):
        score += 80
    if any(hint in path for hint in MODEL_HINTS):
        score += 70
    if any(hint in path for hint in JOB_HINTS):
        score += 75
    if any(hint in path for hint in NOTIFY_HINTS):
        score += 65
    if any(hint in path for hint in CONFIG_HINTS):
        score += 55
    if name.startswith("readme") or name == "agents.md":
        score += 40
    if "/test" in path or path.startswith("test") or "/spec" in path:
        score -= 30
    # 迁移文件常带 jobs/config 等词但主要是历史 DDL，别挤掉真正的任务/模型/路由文件
    if "/migrations/" in path or path.startswith("migrations/"):
        score -= 80
    if name in OPS_FILE_NAMES:
        score += 80
    if "settings/" in path or name in {"settings.py", "base.py"}:
        score += 70
    if name == "models.py":
        score += 40
    # 顶层文件优先于深层文件
    score -= min(rel.count("/"), 6) * 2
    return score


def _read_excerpt(root: Path, rel: str, limit: int = DEFAULT_LINES) -> str | None:
    full = root / rel
    try:
        if full.stat().st_size > MAX_FILE_BYTES:
            return None
        data = full.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()[:limit]
    if not lines:
        return None
    numbered = "\n".join(
        f"{index + 1:>5}| {line[:MAX_LINE_CHARS]}" for index, line in enumerate(lines)
    )
    return numbered


def collect(root: Path, budget_chars: int = 260_000) -> RepoSnapshot:
    files = list_files(root)
    snapshot = RepoSnapshot(
        root=root,
        revision=_git(root, "rev-parse", "HEAD")[:40],
        origin=_sanitize_origin(_git(root, "remote", "get-url", "origin")),
        dirty=bool(_git(root, "status", "--short")),
        files=files,
    )
    ranked = sorted(files, key=lambda item: (-_score(item), item))
    used = 0
    for rel in ranked:
        if used >= budget_chars:
            break
        excerpt = _read_excerpt(root, rel)
        if not excerpt:
            continue
        snapshot.excerpts[rel] = excerpt
        used += len(excerpt)
    snapshot.stack_hints = _stack_hints(snapshot.excerpts)
    return snapshot


def _sanitize_origin(url: str) -> str:
    """去掉可能存在的凭据，避免写进产物。"""
    return re.sub(r"//[^/@]+@", "//", (url or "").strip())


def _stack_hints(excerpts: dict[str, str]) -> list[str]:
    hints: list[str] = []
    for rel, text in excerpts.items():
        name = Path(rel).name.lower()
        if name == "package.json":
            if '"vue"' in text:
                hints.append("Vue 3")
            if '"react"' in text:
                hints.append("React")
            if '"next"' in text:
                hints.append("Next.js")
            if '"vite"' in text:
                hints.append("Vite")
            if '"typescript"' in text:
                hints.append("TypeScript")
        elif name == "pyproject.toml" or name == "requirements.txt":
            if "fastapi" in text.lower():
                hints.append("FastAPI")
            if "sqlalchemy" in text.lower():
                hints.append("SQLAlchemy")
            if "django" in text.lower():
                hints.append("Django")
            if "pytest" in text.lower():
                hints.append("pytest")
        elif name == "build.gradle" or name == "build.gradle.kts":
            if "spring" in text.lower():
                hints.append("Spring")
        elif name == "go.mod":
            hints.append("Go")
        elif name == "cargo.toml":
            hints.append("Rust")
    seen: list[str] = []
    for item in hints:
        if item not in seen:
            seen.append(item)
    return seen[:12]


FILENAME_LINE = re.compile(r"^\s*(\d+)\|\s?(.*)$")


def excerpt_lines(excerpt: str) -> int:
    count = 0
    for line in excerpt.splitlines():
        match = FILENAME_LINE.match(line)
        if match:
            count = max(count, int(match.group(1)))
    return count


def files_under(snapshot: RepoSnapshot, prefixes: list[str], limit: int = 24) -> dict[str, str]:
    """按模块路径取源码片段，只从已读过的文件里挑，保证行号可信。"""
    picked: dict[str, str] = {}
    normalized = [item.strip("/").lower() for item in prefixes if item.strip()]
    for rel, excerpt in snapshot.excerpts.items():
        low = rel.lower()
        if normalized and not any(low == prefix or low.startswith(prefix + "/") for prefix in normalized):
            continue
        if _score(rel) < 0:
            continue
        picked[rel] = excerpt
        if len(picked) >= limit:
            break
    return picked


def tree_text(files: list[str], limit: int = 400) -> str:
    """给模型看的紧凑目录树。"""
    lines = sorted(files)[:limit]
    return "\n".join(lines)


def context_text(excerpts: dict[str, str], budget_chars: int = 45_000) -> str:
    chunks: list[str] = []
    used = 0
    for rel, excerpt in excerpts.items():
        block = f"### {rel}\n{excerpt}\n"
        if used + len(block) > budget_chars:
            break
        chunks.append(block)
        used += len(block)
    return "\n".join(chunks)


def node_binary() -> str:
    return _which_node()
