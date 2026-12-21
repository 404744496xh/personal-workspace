"""从项目本地文件夹同步 AGENTS.md 与项目技能。

约定：
- AGENTS.md 放在仓库根目录
- 项目技能放在 `<根>/.agents/skills/<slug>/SKILL.md`，同时兼容 `skills/`、`.claude/skills/`、`.zcode/skills/`
仅独立服务可用；线上插件访问不到本机磁盘。
"""

import io
import zipfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.projects import agents as agents_service
from app.modules.projects.models import Project
from app.modules.skills import service as skills_service

MAX_AGENTS_BYTES = 200_000
MAX_SKILL_FILES = 200
MAX_SKILL_FILE_BYTES = 1024 * 1024
MAX_SKILL_TOTAL_BYTES = 10 * 1024 * 1024
SKILL_DIRS = (
    ".agents/skills",
    "skills",
    ".claude/skills",
    ".zcode/skills",
)
IGNORED_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}


def _resolve_dir(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ApiError.bad_request("本地文件夹必须是绝对路径")
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise ApiError.bad_request("本地文件夹不存在") from error
    if not resolved.is_dir():
        raise ApiError.bad_request("本地文件夹不是目录")
    return resolved


def _pick_repo(project: Project, repo: str | None) -> dict:
    repos = [
        item
        for item in (project.repos or [])
        if isinstance(item, dict) and str(item.get("localPath") or "").strip()
    ]
    if not repos:
        raise ApiError.bad_request("项目还没有配置本地文件夹")
    if repo:
        target = next(
            (item for item in repos if str(item.get("id")) == repo),
            None,
        )
        if target is None:
            raise ApiError.bad_request("该仓库没有配置本地文件夹")
        return target
    return repos[0]


def _read_agents(root: Path) -> str | None:
    for name in ("AGENTS.md", "Agents.md", "agents.md"):
        candidate = root / name
        if candidate.is_file():
            data = candidate.read_bytes()
            if len(data) > MAX_AGENTS_BYTES:
                raise ApiError.bad_request("AGENTS.md 超过 200KB，未同步")
            return data.decode("utf-8", errors="replace")
    return None


def _discover_skill_dirs(root: Path) -> list[Path]:
    found: dict[str, Path] = {}
    for relative in SKILL_DIRS:
        base = root / relative
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            if not (entry / "SKILL.md").is_file():
                continue
            slug = entry.name.lower()
            found.setdefault(slug, entry)
    return list(found.values())


def _zip_skill_dir(directory: Path) -> bytes:
    buffer = io.BytesIO()
    total = 0
    count = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(directory.rglob("*")):
            if not file.is_file() or file.is_symlink():
                continue
            relative = file.relative_to(directory)
            if any(part in IGNORED_DIRS for part in relative.parts):
                continue
            data = file.read_bytes()
            if len(data) > MAX_SKILL_FILE_BYTES:
                raise ApiError.bad_request(f"技能文件超过 1MB：{relative}")
            count += 1
            total += len(data)
            if count > MAX_SKILL_FILES:
                raise ApiError.bad_request("技能文件数量超过 200 个")
            if total > MAX_SKILL_TOTAL_BYTES:
                raise ApiError.bad_request("技能解压后总大小超过 10MB")
            archive.writestr(relative.as_posix(), data)
    return buffer.getvalue()


async def _attach_project(
    session: AsyncSession, owner: str, name: str, project: str
) -> None:
    skill = await skills_service.get_owned_skill(session, owner, name)
    projects = list(skill.projects or [])
    if project in projects:
        return
    projects.append(project)
    skill.projects = projects
    await session.commit()


async def sync_local(
    session: AsyncSession,
    owner: str,
    project_name: str,
    repo: str | None = None,
    *,
    sync_agents: bool = True,
    sync_skills: bool = True,
) -> dict:
    if not get_settings().local_git_enabled:
        raise ApiError(403, "LOCAL_SYNC_DISABLED", "本机文件同步已关闭")

    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project_name)
    )
    if project is None:
        raise ApiError.not_found()

    meta = _pick_repo(project, repo)
    root = _resolve_dir(str(meta.get("localPath") or ""))
    warnings: list[str] = []
    agents_updated = False

    if sync_agents:
        content = _read_agents(root)
        if content is None:
            warnings.append("没有找到 AGENTS.md")
        else:
            await agents_service.save_agents(session, owner, project_name, content)
            agents_updated = True

    imported: list[dict] = []
    if sync_skills:
        for directory in _discover_skill_dirs(root):
            payload = _zip_skill_dir(directory)
            result = await skills_service.import_zip(session, owner, payload, True)
            for item in result.get("imported") or []:
                await _attach_project(
                    session, owner, str(item.get("name") or ""), project_name
                )
                imported.append(
                    {"slug": item.get("slug"), "title": item.get("title")}
                )
        if not imported:
            warnings.append("没有找到项目技能（.agents/skills/<name>/SKILL.md）")

    return {
        "agents": agents_updated,
        "skills": imported,
        "warnings": warnings,
        "root": str(root),
    }
