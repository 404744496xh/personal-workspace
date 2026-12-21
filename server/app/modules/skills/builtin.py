"""内置技能：repo-wiki 与 archify。

这两份技能是工作台自身的工作流依赖（生成项目 Wiki 需要 archify），
所以对所有账号只读可见。数据不落库、不按用户复制：直接从磁盘读取，
进程内缓存一份；同 slug 的用户副本会被内置版本覆盖。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from app.modules.skills.models import Skill
from app.modules.skills.service import parse_directory
from app.modules.wiki.repo_wiki import find_archify_dir

logger = logging.getLogger(__name__)

BUILTIN_OWNER = "__builtin__"
BUILTIN_PREFIX = "builtin-"
IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
IGNORED_NAMES = {".DS_Store"}

_settings: Settings | None = None
_cache: dict[tuple[str, str], Skill | None] = {}


def configure(settings: Settings) -> None:
    """应用启动时绑定当前配置，测试可以换成临时目录。"""
    global _settings
    _settings = settings


def enabled() -> bool:
    return bool(_settings and _settings.builtin_skills_enabled)


def repo_skills_dir(settings: Settings) -> Path:
    configured = settings.builtin_skills_dir.strip()
    if configured:
        return Path(configured).expanduser()
    # server/app/services -> 仓库根目录
    return Path(__file__).resolve().parents[3] / "skills"


def _sources() -> list[tuple[str, Path]]:
    if not enabled():
        return []
    assert _settings is not None
    sources: list[tuple[str, Path]] = []
    repo_wiki = repo_skills_dir(_settings) / "repo-wiki"
    if (repo_wiki / "SKILL.md").is_file():
        sources.append(("repo-wiki", repo_wiki))
    archify = find_archify_dir(_settings)
    if archify is not None:
        sources.append(("archify", archify))
    return sources


def _read_files(root: Path) -> tuple[dict[str, bytes], datetime]:
    files: dict[str, bytes] = {}
    latest = 0.0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name in IGNORED_NAMES:
            continue
        relative = path.relative_to(root).as_posix()
        if any(part in IGNORED_DIRS for part in relative.split("/")):
            continue
        try:
            files[relative] = path.read_bytes()
            latest = max(latest, path.stat().st_mtime)
        except OSError as error:
            logger.warning("内置技能读取失败：%s (%s)", path, error)
    updated = datetime.fromtimestamp(latest, UTC) if latest else datetime.now(UTC)
    return files, updated


def _load(slug: str, root: Path) -> Skill | None:
    key = (slug, str(root.resolve()))
    if key in _cache:
        return _cache[key]

    files, updated = _read_files(root)
    try:
        parsed = parse_directory(files, directory=slug)
    except Exception as error:  # noqa: BLE001 - 内置技能损坏不应影响技能列表
        logger.warning("内置技能解析失败：%s (%s)", root, error)
        parsed = None
    if parsed is None:
        _cache[key] = None
        return None

    skill = Skill(
        name=f"{BUILTIN_PREFIX}{slug}",
        owner=BUILTIN_OWNER,
        title=parsed.title,
        # 固定 slug，避免 SKILL.md 的 name 字段写法不同导致用户侧同名判断失效
        slug=slug,
        description=parsed.description,
        content=parsed.content,
        projects=[],
        tags=[],
        files=parsed.files,
        source="BUILTIN",
        created_at=updated,
        updated_at=updated,
    )
    _cache[key] = skill
    return skill


def all() -> list[Skill]:
    result: list[Skill] = []
    for slug, root in _sources():
        skill = _load(slug, root)
        if skill is not None:
            result.append(skill)
    return result


def get(name: str) -> Skill | None:
    if not name.startswith(BUILTIN_PREFIX):
        return None
    return next((skill for skill in all() if skill.name == name), None)
