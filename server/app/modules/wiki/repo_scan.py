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
# 只读文本源码；超大源码文件仍按窗口摘录，不能因为体积被整文件丢弃
MAX_FILE_BYTES = 2_000_000
MAX_LINE_CHARS = 400
DEFAULT_LINES = 650
MAX_EXCERPT_CHARS = 36_000
HEAD_LINES = 50
TAIL_LINES = 60
CLASS_BLOCK_LINES = 14
CLASS_BLOCK_LINES_MODEL = 22
ACTION_BLOCK_LINES = 4
DEF_BLOCK_LINES = 8
MAX_OUTLINE_LINES = 120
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
MODEL_HINTS = (
    "model", "models", "schema", "schemas", "serializer", "serializers",
    "entity", "entities", "domain", "choices", "status",
)
JOB_HINTS = ("task", "tasks", "reminder", "reminders", "signal", "signals", "celery", "schedule", "scheduler", "jobs", "worker")
NOTIFY_HINTS = ("notify", "notification", "message", "wechat", "wecom", "mail", "sms", "push")
CONFIG_HINTS = ("config", "settings", "dockerfile", "docker-compose", "compose", "nginx", "deploy", "ci", "env.example")
SERVICE_HINTS = ("service", "services", "tools", "utils", "helper", "helpers", "report", "reports", "import", "export", "swagger")
LOW_VALUE_NAMES = {"__init__.py", "apps.py", "admin.py", "conftest.py"}
TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)tests?\.py$|\.(test|spec)\.[jt]sx?$")


@dataclass
class RepoSnapshot:
    root: Path
    revision: str = ""
    origin: str = ""
    dirty: bool = False
    files: list[str] = field(default_factory=list)
    excerpts: dict[str, str] = field(default_factory=dict)
    # 每个源码文件的类/函数/路由动作索引，预算不够看全文时用于业务域识别
    outlines: dict[str, str] = field(default_factory=dict)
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
    if any(hint in path for hint in SERVICE_HINTS):
        score += 45
    if name.startswith("readme") or name == "agents.md":
        score += 40
    if is_low_value(rel):
        score -= 30
    if name in OPS_FILE_NAMES:
        score += 80
    if "settings/" in path or name in {"settings.py", "base.py"}:
        score += 70
    if name == "models.py":
        score += 40
    # 顶层文件优先于深层文件；深度惩罚不能把 serializers/urls/utils 压成负分
    score -= min(rel.count("/"), 4)
    return score


def is_low_value(rel: str) -> bool:
    """测试、迁移和框架声明文件对业务理解价值低，不占摘录预算。"""
    low = rel.lower()
    name = Path(low).name
    if name in LOW_VALUE_NAMES:
        return True
    if "/migrations/" in low or low.startswith("migrations/"):
        return True
    return bool(TEST_PATH_RE.search(low))


def _read_lines(root: Path, rel: str, max_bytes: int = MAX_FILE_BYTES) -> list[str] | None:
    full = root / rel
    try:
        if full.stat().st_size > max_bytes:
            return None
        data = full.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace").splitlines()


PY_CLASS_RE = re.compile(r"^class\s+(\w+)")
PY_TOP_DEF_RE = re.compile(r"^(?:async\s+)?def\s+(\w+)")
PY_METHOD_RE = re.compile(r"^\s+(?:async\s+)?def\s+(\w+)")
PY_ACTION_RE = re.compile(r"^\s+@action\(")
PY_TASK_DECORATOR_RE = re.compile(r"^@(?:shared_task|receiver|celery_task)\b")
GENERIC_DEF_RE = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?"
    r"(?:function|class|interface|type|enum)\s+\w+"
    r"|^(?:export\s+)?(?:const|let|var)\s+[A-Za-z_]\w*\s*="
)
PY_CHOICES_HINTS = ("CHOICES", "choices=", "help_text", "verbose_name")
MODEL_BLOCK_NAMES = {"models.py", "serializers.py"}


def _merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if start > end:
            continue
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _range_lines(ranges: list[tuple[int, int]]) -> int:
    return sum(end - start + 1 for start, end in ranges)


def _class_block_len(lines: list[str], index: int) -> int:
    limit = min(len(lines), index + 60)
    sample = "\n".join(lines[index:limit])
    if any(hint in sample for hint in PY_CHOICES_HINTS):
        return CLASS_BLOCK_LINES_MODEL
    return CLASS_BLOCK_LINES


def _select_excerpt_ranges(lines: list[str], limit: int) -> list[tuple[int, int]]:
    """大文件不只取开头：保留头尾，并抽所有类定义、路由动作与顶层函数。"""
    total = len(lines)
    if total <= limit:
        return [(0, total - 1)]
    blocks: list[list[tuple[int, int]]] = [[], [], [], []]
    # 优先级：类块（含字段/choices）→ 路由动作/定时任务 → 头尾 → 顶层函数
    for index, line in enumerate(lines):
        if PY_CLASS_RE.match(line):
            size = _class_block_len(lines, index)
            blocks[0].append((index, min(total - 1, index + size - 1)))
        elif PY_ACTION_RE.match(line):
            blocks[1].append((index, min(total - 1, index + ACTION_BLOCK_LINES - 1)))
        elif PY_TASK_DECORATOR_RE.match(line):
            blocks[1].append((index, min(total - 1, index + DEF_BLOCK_LINES - 1)))
        elif PY_TOP_DEF_RE.match(line):
            start = index - 1 if index > 0 and lines[index - 1].startswith("@") else index
            blocks[3].append((start, min(total - 1, index + DEF_BLOCK_LINES - 1)))
        elif GENERIC_DEF_RE.match(line):
            blocks[0].append((index, min(total - 1, index + 10)))
    blocks[2].append((0, min(total - 1, HEAD_LINES - 1)))
    blocks[2].append((max(0, total - TAIL_LINES), total - 1))

    selected: list[tuple[int, int]] = []
    used = 0
    for group in blocks:
        for start, end in group:
            trial = _merge_ranges([*selected, (start, end)])
            count = _range_lines(trial)
            if count <= limit:
                selected = trial
                used = count
            elif selected:
                # 块放不下时截短到剩余额度，至少保留定义头几行
                remain = limit - used
                if remain >= 4:
                    selected = _merge_ranges(
                        [*selected, (start, min(end, start + remain - 1))]
                    )
                    used = _range_lines(selected)
    return _merge_ranges(selected)


def _build_excerpt(rel: str, lines: list[str], limit: int = DEFAULT_LINES) -> str | None:
    if not lines:
        return None
    ranges = _select_excerpt_ranges(lines, limit)
    parts: list[str] = []
    last_end = -1
    for start, end in ranges:
        if last_end >= 0 and start > last_end + 1:
            parts.append("     ⋮")
        for index in range(start, end + 1):
            text = lines[index][:MAX_LINE_CHARS]
            parts.append(f"{index + 1:>5}| {text}")
        last_end = end
    excerpt = "\n".join(parts)
    if len(excerpt) > MAX_EXCERPT_CHARS:
        head = int(MAX_EXCERPT_CHARS * 0.6)
        tail = MAX_EXCERPT_CHARS - head - 16
        excerpt = excerpt[:head] + "\n     ⋮（已截断）\n" + excerpt[-tail:]
    return excerpt


def _doc_line(lines: list[str], index: int, lookahead: int = 3) -> str:
    for offset in range(1, lookahead + 1):
        if index + offset >= len(lines):
            return ""
        text = lines[index + offset].strip()
        if not text:
            continue
        if text.startswith(('"""', "'''")):
            return text.strip("\"'").strip()[:120]
        if text.startswith(("r\"\"\"", "r'''")):
            return text[1:].strip("\"'").strip()[:120]
        return ""
    return ""


def _build_outline(rel: str, lines: list[str]) -> str:
    """紧凑符号索引：给预算有限的规划阶段看每个文件有哪些类、函数、接口动作。"""
    if not rel.lower().endswith(".py"):
        return ""
    rows: list[str] = []
    for raw in lines[:20]:
        text = raw.strip()
        if text.startswith(('"""', "'''")):
            doc = text.strip("\"'").strip()
            if doc:
                rows.append(f'module: {doc[:120]}')
            break
        if text and not text.startswith(("#", "from ", "import ")):
            break
    for index, line in enumerate(lines):
        line_no = index + 1
        class_match = PY_CLASS_RE.match(line)
        if class_match:
            doc = _doc_line(lines, index)
            header = line.strip()[:120]
            rows.append(f"L{line_no} {header}" + (f" // {doc}" if doc else ""))
            continue
        def_match = PY_TOP_DEF_RE.match(line)
        if def_match:
            doc = _doc_line(lines, index)
            task = ""
            if index > 0 and PY_TASK_DECORATOR_RE.match(lines[index - 1]):
                name_match = re.search(r"name=['\"]([^'\"]+)", lines[index - 1])
                task = f" [{name_match.group(1)}]" if name_match else " [task]"
            label = line.strip()[:100]
            rows.append(f"L{line_no} {label}{task}" + (f" // {doc}" if doc else ""))
            continue
        action_match = PY_ACTION_RE.match(line)
        if action_match:
            url_path = re.search(r"url_path=['\"]([^'\"]+)", line)
            next_def = lines[index + 1].strip() if index + 1 < len(lines) else ""
            label = f"@action {url_path.group(1)}" if url_path else "@action"
            if next_def.startswith("def ") or next_def.startswith("async def "):
                label += f" -> {next_def[:60]}"
            rows.append(f"L{line_no} {label}")
            continue
        if line.startswith("router.register("):
            rows.append(f"L{line_no} {line.strip()[:120]}")
        if len(rows) >= MAX_OUTLINE_LINES:
            rows.append("…")
            break
    return "\n".join(rows)


def _read_excerpt(root: Path, rel: str, limit: int = DEFAULT_LINES) -> str | None:
    lines = _read_lines(root, rel)
    if lines is None:
        return None
    return _build_excerpt(rel, lines, limit)


def collect(root: Path, budget_chars: int = 1_100_000) -> RepoSnapshot:
    files = list_files(root)
    snapshot = RepoSnapshot(
        root=root,
        revision=_git(root, "rev-parse", "HEAD")[:40],
        origin=_sanitize_origin(_git(root, "remote", "get-url", "origin")),
        dirty=bool(_git(root, "status", "--short")),
        files=files,
    )
    candidates = [
        rel
        for rel in files
        if not _is_ignored(rel) and not is_low_value(rel)
    ]
    ranked = sorted(candidates, key=lambda item: (-_score(item), item))
    used = 0
    for rel in ranked:
        lines = _read_lines(root, rel)
        if lines is None:
            continue
        outline = _build_outline(rel, lines)
        if outline:
            snapshot.outlines[rel] = outline
        if used >= budget_chars:
            continue
        excerpt = _build_excerpt(rel, lines)
        if not excerpt:
            continue
        if used + len(excerpt) > budget_chars and snapshot.excerpts:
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
        if is_low_value(rel):
            continue
        picked[rel] = excerpt
        if len(picked) >= limit:
            break
    return picked


def tree_text(files: list[str], limit: int = 400) -> str:
    """给模型看的紧凑目录树。"""
    lines = sorted(files)[:limit]
    return "\n".join(lines)


def _allocate_budget(lengths: list[int], budget_chars: int, overhead: int) -> list[int]:
    """按「水桶接水」公平分配：小文件全给，大文件平分剩余预算，避免后面的文件被挤没。"""
    total = sum(length + overhead for length in lengths)
    if total <= budget_chars:
        return list(lengths)
    low, high = 0, max(lengths, default=0)
    while low < high:
        mid = (low + high + 1) // 2
        used = sum(min(length, mid) + overhead for length in lengths)
        if used <= budget_chars:
            low = mid
        else:
            high = mid - 1
    return [min(length, low) for length in lengths]


def _trim_middle(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    if limit < 80:
        return text[:limit]
    head = int(limit * 0.6)
    tail = limit - head - 16
    return text[:head] + "\n     ⋮（截断）\n" + text[-tail:]


def context_text(excerpts: dict[str, str], budget_chars: int = 45_000) -> str:
    items = [(rel, excerpt) for rel, excerpt in excerpts.items() if excerpt]
    if not items:
        return ""
    overhead = 12
    lengths = [len(excerpt) for _, excerpt in items]
    limits = _allocate_budget(lengths, budget_chars, overhead)
    chunks: list[str] = []
    for (rel, excerpt), limit in zip(items, limits, strict=True):
        if limit <= 0:
            continue
        chunks.append(f"### {rel}\n{_trim_middle(excerpt, limit)}\n")
    return "\n".join(chunks)


def outlines_text(outlines: dict[str, str], budget_chars: int = 80_000) -> str:
    items = [(rel, outline) for rel, outline in outlines.items() if outline]
    if not items:
        return ""
    overhead = 12
    lengths = [len(outline) for _, outline in items]
    limits = _allocate_budget(lengths, budget_chars, overhead)
    chunks: list[str] = []
    for (rel, outline), limit in zip(items, limits, strict=True):
        if limit <= 0:
            continue
        chunks.append(f"### {rel}\n{_trim_middle(outline, limit)}\n")
    return "\n".join(chunks)


def node_binary() -> str:
    return _which_node()
