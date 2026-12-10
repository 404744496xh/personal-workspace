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

from app.api.errors import ApiError
from app.db import isoformat, utcnow
from app.models.skill import Skill
from app.schemas.skill import SkillUpsertRequest

MAX_ZIP_BYTES = 10 * 1024 * 1024
MAX_FILES = 200
MAX_FILE_BYTES = 1024 * 1024
MAX_UNZIPPED_BYTES = 10 * 1024 * 1024
MAX_SKILL_BYTES = 2 * 1024 * 1024
MAX_SKILLS = 50
MAX_PATH = 300
SKILL_FILE = "skill.md"
IGNORED_PREFIXES = ("__MACOSX/",)
IGNORED_NAMES = {".DS_Store"}


@dataclass
class ParsedSkill:
    title: str
    slug: str
    description: str | None
    content: str
    files: list[dict]


def slugify(value: str) -> str:
    slug = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "-", value.strip().lower())
    slug = slug.strip("-")[:64]
    return slug or "skill"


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


def _decode(data: bytes) -> tuple[bool, str]:
    try:
        return True, data.decode("utf-8")
    except UnicodeDecodeError:
        return False, base64.b64encode(data).decode("ascii")


def _content_type(path: str) -> str:
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def _file_entry(path: str, data: bytes) -> dict:
    is_text, content = _decode(data)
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
        if ".." in path.split("/"):
            raise ApiError.bad_request("压缩包包含非法路径")
        if len(path) > MAX_PATH:
            raise ApiError.bad_request("文件路径过长")
        file_count += 1
        if file_count > MAX_FILES:
            raise ApiError.bad_request(f"文件数量超过 {MAX_FILES} 个")
        if info.file_size > MAX_FILE_BYTES:
            raise ApiError.bad_request("单个文件不能超过 1MB")
        total += info.file_size
        if total > MAX_UNZIPPED_BYTES:
            raise ApiError.bad_request("解压后总大小不能超过 10MB")
        entries[path] = archive.read(info)

    if not entries:
        raise ApiError.bad_request("压缩包为空")

    # 去掉所有文件共同的外层目录，兼容「压缩文件夹」生成的包
    common = _common_prefix(list(entries.keys()))
    stripped = {
        (path[len(common) :] if common and path.startswith(common) else path): value
        for path, value in entries.items()
    }

    if SKILL_FILE in {path.lower() for path in stripped}:
        path = next(path for path in stripped if path.lower() == SKILL_FILE)
        return [_build_skill("", stripped, path)]

    groups: dict[str, dict[str, bytes]] = {}
    for path in stripped:
        if not path.lower().endswith(SKILL_FILE):
            continue
        directory = path[: -len("SKILL.md")].rstrip("/")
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


def _find_skill_md(files: dict[str, bytes]) -> str:
    for path in files:
        if path.lower() == SKILL_FILE:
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
    file_entries = [
        _file_entry(path, data) for path, data in sorted(files.items())
    ]
    if sum(entry["size"] for entry in file_entries) > MAX_SKILL_BYTES:
        raise ApiError.bad_request("单个 Skill 不能超过 2MB")
    return ParsedSkill(
        title=title,
        slug=slugify(front.get("name") or title),
        description=description,
        content=text,
        files=file_entries,
    )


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
        "updatedAt": isoformat(skill.updated_at) or "",
    }


def skill_view(skill: Skill) -> dict:
    return {
        **skill_summary(skill),
        "content": skill.content or "",
        "files": list(skill.files or []),
    }


async def list_skills(
    session: AsyncSession, owner: str, keyword: str, project: str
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
        select(Skill).where(*conditions).order_by(Skill.updated_at.desc(), Skill.name.asc())
    )
    skills = list(result)
    if project:
        skills = [skill for skill in skills if project in (skill.projects or [])]
    return skills


async def get_skill(session: AsyncSession, owner: str, name: str) -> Skill:
    skill = await session.scalar(select(Skill).where(Skill.owner == owner, Skill.name == name))
    if skill is None:
        raise ApiError.not_found()
    return skill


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
    skill = await get_skill(session, owner, name)
    await _ensure_slug_free(session, owner, payload.slug, exclude=name)
    skill.title = payload.title
    skill.slug = payload.slug
    skill.description = (payload.description or "").strip() or None
    if payload.content is not None:
        skill.content = payload.content
    if payload.projects is not None:
        skill.projects = normalize_projects(payload.projects)
    if payload.tags is not None:
        skill.tags = normalize_tags(payload.tags)
    skill.updated_at = utcnow()
    await session.commit()
    await session.refresh(skill)
    return skill


async def update_projects(
    session: AsyncSession, owner: str, name: str, projects: list[str] | None
) -> Skill:
    skill = await get_skill(session, owner, name)
    skill.projects = normalize_projects(projects)
    skill.updated_at = utcnow()
    await session.commit()
    await session.refresh(skill)
    return skill


async def delete_skill(session: AsyncSession, owner: str, name: str) -> None:
    skill = await get_skill(session, owner, name)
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
                        "title": item.title,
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
