"""技能：zip 包解析、CRUD、下载。

zip 结构按插件约定：可以是一堆 SKILL.md 的多技能包，也可以是根目录单个 SKILL.md。
文件内容全量存 JSON，技能包本身很小，不值得拆存储。
"""

import base64
import io
import mimetypes
import re
import zipfile
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.projects.models import Project
from app.modules.skills.models import Skill
from app.modules.skills.schemas import SkillUpsertRequest

# 技能包里有运行时依赖（如 archify 的渲染器 + 示例 HTML），按可运行的整包放宽
MAX_ZIP_BYTES = 32 * 1024 * 1024
MAX_FILES = 500
MAX_FILE_BYTES = 1024 * 1024
MAX_UNZIPPED_BYTES = 32 * 1024 * 1024
MAX_SKILL_BYTES = 24 * 1024 * 1024
MAX_SKILLS = 50
MAX_PATH = 300
SKILL_FILE = "skill.md"
IGNORED_PREFIXES = ("__MACOSX/",)
IGNORED_NAMES = {".DS_Store"}
SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
TEXT_EXTENSIONS = {
    ".md", ".markdown", ".txt", ".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".conf", ".env", ".csv", ".tsv", ".xml", ".html", ".htm", ".css", ".scss",
    ".less", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".py", ".sh",
    ".bash", ".bat", ".cmd", ".ps1", ".sql", ".java", ".kt", ".go", ".rs", ".rb",
    ".php", ".c", ".h", ".cpp", ".hpp", ".cs", ".swift", ".svg", ".gitignore",
}


@dataclass
class ParsedSkill:
    title: str
    slug: str
    description: str | None
    content: str
    files: list[dict]


def slugify(value: str) -> str:
    """和插件一致：只保留小写字母数字，中文名退回随机 slug。"""
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    slug = slug[:64].strip("-")
    if not slug:
        return f"skill-{uuid4().hex[:6]}"
    return slug


def validate_slug(slug: str) -> str:
    text = (slug or "").strip()
    if not SLUG_PATTERN.fullmatch(text):
        raise ApiError.bad_request("slug 只能用小写字母、数字和连字符，且不超过 64 位")
    return text


def normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: list[str] = []
    for tag in tags:
        trimmed = tag.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
        if len(seen) >= 10:
            break
    return seen


def normalize_projects(projects: list[str] | None) -> list[str]:
    if not projects:
        return []
    seen: list[str] = []
    for project in projects:
        trimmed = project.strip()
        if trimmed and trimmed not in seen:
            seen.append(trimmed)
    return seen


def _decode(path: str, data: bytes) -> tuple[bool, str]:
    suffix = ("." + path.rsplit(".", 1)[-1].lower()) if "." in path.rsplit("/", 1)[-1] else ""
    if suffix not in TEXT_EXTENSIONS:
        return False, base64.b64encode(data).decode("ascii")
    try:
        return True, data.decode("utf-8")
    except UnicodeDecodeError:
        # 声明为文本但含非法 UTF-8 时按文本兜底，和插件一致
        return True, data.decode("utf-8", errors="replace")


def _content_type(path: str) -> str:
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def _file_entry(path: str, data: bytes) -> dict:
    is_text, content = _decode(path, data)
    return {
        "path": path,
        "size": len(data),
        "contentType": _content_type(path),
        "text": is_text,
        "content": content,
    }


def _frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    result: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip().lower()] = value.strip().strip("\"'")
    return result


def _first_heading(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip() or None
    return None


def _first_paragraph(text: str) -> str | None:
    body = text
    if body.startswith("---"):
        end = body.find("\n---", 3)
        if end >= 0:
            body = body[end + 4 :]
    for block in re.split(r"\n\s*\n", body):
        stripped = " ".join(block.split())
        if stripped and not stripped.startswith("#") and not stripped.startswith("```"):
            return stripped[:200]
    return None


def _title_from(front: dict[str, str], text: str, fallback: str) -> str:
    return (
        front.get("name")
        or _first_heading(text)
        or fallback
        or "未命名Skill"
    )[:200]


def parse_zip(data: bytes) -> list[ParsedSkill]:
    if len(data) > MAX_ZIP_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ApiError.bad_request("压缩包格式不正确") from error

    entries: dict[str, bytes] = {}
    total = 0
    file_count = 0
    for info in archive.infolist():
        if info.is_dir():
            continue
        path = info.filename.replace("\\", "/")
        if any(path.startswith(prefix) for prefix in IGNORED_PREFIXES):
            continue
        if path.rsplit("/", 1)[-1] in IGNORED_NAMES:
            continue
        # 和插件一致：非法路径的文件直接丢弃，不让整包失败
        if ".." in path.split("/") or len(path) > MAX_PATH:
            continue
        file_count += 1
        if file_count > MAX_FILES:
            raise ApiError.bad_request(f"文件数量超过 {MAX_FILES} 个")
        if info.file_size > MAX_FILE_BYTES:
            raise ApiError.bad_request(
                f"单个文件不能超过 {MAX_FILE_BYTES // (1024 * 1024)}MB")
        total += info.file_size
        if total > MAX_UNZIPPED_BYTES:
            raise ApiError.bad_request(
                f"解压后总大小不能超过 {MAX_UNZIPPED_BYTES // (1024 * 1024)}MB")
        entries[path] = archive.read(info)

    if not entries:
        raise ApiError.bad_request("压缩包为空")

    # 去掉所有文件共同的外层目录，兼容「压缩文件夹」生成的包
    common = _common_prefix(list(entries.keys()))
    stripped = {
        (path[len(common) :] if common and path.startswith(common) else path): value
        for path, value in entries.items()
    }

    if any(_is_skill_md(path) for path in stripped):
        path = next(path for path in stripped if _is_skill_md(path))
        return [_build_skill("", stripped, path)]

    groups: dict[str, dict[str, bytes]] = {}
    for path in stripped:
        if not _is_skill_md(path):
            continue
        directory = path[: -len(path.rsplit("/", 1)[-1])].rstrip("/")
        if directory:
            groups[directory] = {
                item_path[len(directory) + 1 :]: item_value
                for item_path, item_value in stripped.items()
                if item_path.startswith(directory + "/")
            }
    if not groups:
        raise ApiError.bad_request("没有找到 SKILL.md")

    return [
        _build_skill(directory, files, _find_skill_md(files))
        for directory, files in groups.items()
    ]


def _is_skill_md(path: str) -> bool:
    return path.rsplit("/", 1)[-1].lower() == SKILL_FILE


def _find_skill_md(files: dict[str, bytes]) -> str:
    for path in files:
        if _is_skill_md(path):
            return path
    return SKILL_FILE


def _common_prefix(paths: list[str]) -> str:
    if len(paths) <= 1:
        return ""
    split = [path.split("/") for path in paths]
    first = split[0]
    if len(first) <= 1:
        return ""
    prefix: list[str] = []
    for parts in zip(*split, strict=False):
        if len(set(parts)) != 1:
            break
        prefix.append(parts[0])
    if not prefix or len(prefix) >= len(first):
        return ""
    return "/".join(prefix) + "/"


def _build_skill(directory: str, files: dict[str, bytes], md_path: str) -> ParsedSkill:
    raw = files.get(md_path, b"")
    text = raw.decode("utf-8", errors="replace")
    front = _frontmatter(text)
    fallback = directory.rsplit("/", 1)[-1] if directory else ""
    title = _title_from(front, text, fallback)
    description = (front.get("description") or _first_paragraph(text) or None)
    if description:
        description = description[:1000]
    # 文件清单包含 SKILL.md 本身，和线上清单保持一致
    file_entries = [
        _file_entry(path, data) for path, data in sorted(files.items())
    ]
    if sum(len(data) for data in files.values()) > MAX_SKILL_BYTES:
        raise ApiError.bad_request(
            f"单个 Skill 不能超过 {MAX_SKILL_BYTES // (1024 * 1024)}MB")
    return ParsedSkill(
        title=title,
        slug=slugify(front.get("name") or title),
        description=description,
        content=text,
        files=file_entries,
    )


def parse_directory(files: dict[str, bytes], directory: str = "") -> ParsedSkill | None:
    """把目录里的文件按单个 Skill 解析；没有 SKILL.md 时返回 None。

    内置技能直接读磁盘，不经过 zip，但仍复用 zip 的字段归一化规则。
    """
    if not any(_is_skill_md(path) for path in files):
        return None
    path = next(path for path in files if _is_skill_md(path))
    return _build_skill(directory, files, path)


def skill_summary(skill: Skill) -> dict:
    files = skill.files or []
    return {
        "name": skill.name,
        "title": skill.title,
        "slug": skill.slug,
        "description": skill.description,
        "projects": list(skill.projects or []),
        "tags": list(skill.tags or []),
        "fileCount": len(files),
        "totalSize": sum(int(item.get("size", 0)) for item in files),
        "source": skill.source,
        "builtin": skill.source == "BUILTIN",
        "updatedAt": isoformat(skill.updated_at) or "",
    }


def skill_view(skill: Skill) -> dict:
    return {
        **skill_summary(skill),
        "content": skill.content or "",
        "files": list(skill.files or []),
    }


async def list_skills(
    session: AsyncSession,
    owner: str,
    keyword: str,
    project: str,
    *,
    include_builtin: bool = True,
) -> list[Skill]:
    conditions = [Skill.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(
            or_(
                Skill.title.ilike(needle),
                Skill.description.ilike(needle),
                Skill.content.ilike(needle),
            )
        )
    result = await session.scalars(
        select(Skill).where(*conditions).order_by(Skill.created_at.desc(), Skill.name.asc())
    )
    skills = list(result)
    if project:
        skills = [skill for skill in skills if project in (skill.projects or [])]
    if include_builtin:
        skills = _merge_builtin(skills, keyword, project)
    return skills


def _merge_builtin(
    skills: list[Skill], keyword: str, project: str
) -> list[Skill]:
    """内置技能对每个用户可见；同 slug 的用户副本被内置版本覆盖，避免列表里出现两份。"""
    from app.modules.skills import builtin as builtin_skills

    if not builtin_skills.enabled():
        return skills
    builtins = builtin_skills.all()
    if not builtins:
        return skills
    builtin_slugs = {skill.slug for skill in builtins}
    skills = [skill for skill in skills if skill.slug not in builtin_slugs]
    if project:
        # 内置技能没有项目关联，按项目筛选时不出现
        return skills
    needle = keyword.strip().lower()
    merged: list[Skill] = []
    for skill in builtins:
        if needle:
            # 只匹配元信息；archify 整包内容有 20MB+，每次搜索都扫一遍不划算
            text = " ".join(
                (skill.title, skill.slug, skill.description or "")
            ).lower()
            if needle not in text:
                continue
        merged.append(skill)
    return merged + skills


async def _owned_skill(
    session: AsyncSession, owner: str, name: str
) -> Skill | None:
    return await session.scalar(
        select(Skill).where(Skill.owner == owner, Skill.name == name)
    )


async def get_skill(session: AsyncSession, owner: str, name: str) -> Skill:
    skill = await _owned_skill(session, owner, name)
    if skill is not None:
        return skill
    from app.modules.skills import builtin as builtin_skills

    builtin = builtin_skills.get(name)
    if builtin is not None:
        return builtin
    raise ApiError.not_found()


async def get_owned_skill(session: AsyncSession, owner: str, name: str) -> Skill:
    """只取用户自己的技能；内置技能是只读的，修改/删除时明确报错。"""
    skill = await _owned_skill(session, owner, name)
    if skill is not None:
        return skill
    from app.modules.skills import builtin as builtin_skills

    if builtin_skills.get(name) is not None:
        raise ApiError(400, "BUILTIN_SKILL", "内置技能只读，不能修改或删除")
    raise ApiError.not_found()


async def _ensure_slug_free(
    session: AsyncSession, owner: str, slug: str, exclude: str | None = None
) -> None:
    conditions = [Skill.owner == owner, Skill.slug == slug]
    if exclude:
        conditions.append(Skill.name != exclude)
    existing = await session.scalar(select(Skill).where(*conditions))
    if existing is not None:
        raise ApiError.conflict(f"已存在同名Skill：{slug}")


async def update_skill(
    session: AsyncSession, owner: str, name: str, payload: SkillUpsertRequest
) -> Skill:
    skill = await get_owned_skill(session, owner, name)
    slug = validate_slug(payload.slug)
    await _ensure_slug_free(session, owner, slug, exclude=name)
    # 和插件一致：PUT 是全量覆盖，未传的字段按空处理
    skill.title = payload.title
    skill.slug = slug
    skill.description = (payload.description or "").strip() or None
    skill.content = payload.content or ""
    skill.projects = await normalize_projects_for(session, owner, payload.projects)
    skill.tags = normalize_tags(payload.tags)
    skill.updated_at = utcnow()
    await session.commit()
    await session.refresh(skill)
    return skill


async def normalize_projects_for(
    session: AsyncSession, owner: str, projects: list[str] | None
) -> list[str]:
    """只保留真实存在的项目名，最多 200 个，和插件一致。"""
    names = normalize_projects(projects)[:200]
    if not names:
        return []
    rows = await session.scalars(
        select(Project.name).where(Project.owner == owner, Project.name.in_(names))
    )
    valid = set(rows)
    return [name for name in names if name in valid]


async def update_projects(
    session: AsyncSession, owner: str, name: str, projects: list[str] | None
) -> Skill:
    skill = await get_owned_skill(session, owner, name)
    skill.projects = await normalize_projects_for(session, owner, projects)
    skill.updated_at = utcnow()
    await session.commit()
    await session.refresh(skill)
    return skill


async def delete_skill(session: AsyncSession, owner: str, name: str) -> None:
    skill = await get_owned_skill(session, owner, name)
    await session.delete(skill)
    await session.commit()


async def import_zip(
    session: AsyncSession, owner: str, data: bytes, overwrite: bool
) -> dict:
    parsed = parse_zip(data)
    imported: list[dict] = []
    skipped: list[dict] = []
    for item in parsed:
        existing = await session.scalar(
            select(Skill).where(Skill.owner == owner, Skill.slug == item.slug)
        )
        if existing is not None:
            if not overwrite:
                skipped.append(
                    {
                        "slug": item.slug,
                        "title": existing.title,
                        "reason": "同名Skill已存在",
                    }
                )
                continue
            existing.title = item.title
            existing.description = item.description
            existing.content = item.content
            existing.files = item.files
            existing.updated_at = utcnow()
            await session.commit()
            await session.refresh(existing)
            imported.append(skill_summary(existing))
            continue

        existing_names = await session.scalars(
            select(Skill.name).where(Skill.owner == owner)
        )
        if len(list(existing_names)) >= MAX_SKILLS:
            raise ApiError.bad_request(f"Skill 数量不能超过 {MAX_SKILLS} 个")

        skill = Skill(
            name=str(uuid4()),
            owner=owner,
            title=item.title,
            slug=item.slug,
            description=item.description,
            content=item.content,
            projects=[],
            tags=[],
            files=item.files,
            source="USER",
        )
        session.add(skill)
        await session.commit()
        await session.refresh(skill)
        imported.append(skill_summary(skill))

    return {"total": len(parsed), "imported": imported, "skipped": skipped}


def build_zip(skill: Skill) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("SKILL.md", skill.content or "")
        for item in skill.files or []:
            path = str(item.get("path") or "")
            if not path or path.lower() == SKILL_FILE:
                continue
            content = item.get("content") or ""
            data = (
                content.encode("utf-8")
                if item.get("text", True)
                else base64.b64decode(content)
            )
            archive.writestr(path, data)
    return buffer.getvalue()


def find_file(skill: Skill, path: str) -> dict:
    for item in skill.files or []:
        if item.get("path") == path:
            return item
    raise ApiError.not_found()
