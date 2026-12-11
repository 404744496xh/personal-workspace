"""备份导出与导入。

包结构与插件 v2 一致：manifest.json + data.ndjson + attachments/。
导入时项目名整体重映射，避免和现有数据撞 name。
"""

import hashlib
import io
import json
import mimetypes
import re
import zipfile
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.api.views import project_view, todo_view
from app.db import isoformat, utcnow
from app.models.command import QuickCommand
from app.models.git_history import ProjectGitHistory
from app.models.note import Note
from app.models.note_template import NoteTemplateSet
from app.models.project import Project
from app.models.project_agents import ProjectAgents
from app.models.settings import WorkspaceSettings
from app.models.skill import Skill
from app.models.todo import Todo
from app.services.commands import (
    list_commands,
)
from app.services.notes import list_notes
from app.services.projects import list_projects
from app.services.settings import get_settings
from app.services.skills import list_skills, skill_view
from app.services.storage import Storage
from app.services.todos import list_todos

FORMAT = "personal-workspace-backup"
VERSION = "2"
UPLOAD_PATTERN = re.compile(r"/uploads/([A-Za-z0-9._-]+)")
MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024
MAX_ATTACHMENTS = 2000


def _ndjson(entries: list[dict]) -> str:
    return "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries)


def _collect_attachments(notes: list[Note], storage: Storage) -> tuple[list[dict], list[str]]:
    seen: dict[str, dict] = {}
    warnings: list[str] = []
    for note in notes:
        for filename in UPLOAD_PATTERN.findall(note.content or ""):
            if filename in seen:
                continue
            if not storage.exists(f"uploads/{filename}"):
                warnings.append(f"附件缺失：{filename}")
                continue
            data = storage.read(f"uploads/{filename}")
            digest = hashlib.sha256(data).hexdigest()
            seen[filename] = {
                "path": f"attachments/{digest}",
                "url": f"/uploads/{filename}",
                "filename": filename,
                "mediaType": mimetypes.guess_type(filename)[0] or "application/octet-stream",
                "size": len(data),
                "sha256": digest,
                "_data": data,
            }
    return list(seen.values()), warnings


async def export_zip(session: AsyncSession, owner: str, storage: Storage) -> bytes:
    projects = await list_projects(session, owner)
    todos, _ = await list_todos(session, owner, "", "ALL", "", 1, 10_000)
    commands = await list_commands(session, owner)
    notes = await list_notes(session, owner, "")
    skills = await list_skills(session, owner, "", "")
    agents = list(
        await session.scalars(
            select(ProjectAgents).where(ProjectAgents.owner == owner)
        )
    )
    git_histories = list(
        await session.scalars(
            select(ProjectGitHistory).where(ProjectGitHistory.owner == owner)
        )
    )
    settings = await get_settings(session, owner)
    templates_row = await session.scalar(
        select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
    )

    attachments, warnings = _collect_attachments(notes, storage)
    entries: list[dict] = []
    for project in projects:
        entries.append({"type": "project", "data": project_view(project).model_dump(by_alias=True)})
    for todo in todos:
        entries.append({"type": "todo", "data": todo_view(todo).model_dump(by_alias=True)})
    for command in commands:
        entries.append(
            {
                "type": "command",
                "data": {
                    "name": command.name,
                    "title": command.title,
                    "command": command.command,
                    "note": command.note,
                    "category": command.category,
                    "project": command.project,
                    "tags": list(command.tags or []),
                },
            }
        )
    for note in notes:
        entries.append(
            {
                "type": "note",
                "data": {
                    "name": note.name,
                    "title": note.title,
                    "content": note.content,
                    "summary": note.summary,
                    "tags": list(note.tags or []),
                    "project": note.project,
                    "module": note.module,
                    "todos": list(note.todos or []),
                    "post": note.post,
                },
            }
        )
    for skill in skills:
        entries.append({"type": "skill", "data": skill_view(skill)})
    for item in agents:
        entries.append(
            {
                "type": "agents",
                "data": {
                    "project": item.project,
                    "content": item.content,
                },
            }
        )
    for item in git_histories:
        entries.append(
            {
                "type": "git",
                "data": {
                    "project": item.project,
                    "importedAt": isoformat(item.imported_at),
                    "commits": list(item.commits or []),
                },
            }
        )
    entries.append({"type": "settings", "data": settings.model_dump(by_alias=True)})
    if templates_row is not None and templates_row.templates is not None:
        for template in templates_row.templates:
            entries.append({"type": "noteTemplate", "data": template})

    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "exportedAt": isoformat(utcnow()),
        "baseUrl": "",
        "counts": {
            "projects": len(projects),
            "todos": len(todos),
            "commands": len(commands),
            "notes": len(notes),
            "skills": len(skills),
            "projectAgents": len(agents),
            "projectGit": len(git_histories),
            "settings": 1,
            "noteTemplates": len(templates_row.templates or []) if templates_row else 0,
        },
        "attachments": [
            {key: value for key, value in item.items() if not key.startswith("_")}
            for item in attachments
        ],
        "warnings": warnings,
    }

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr("data.ndjson", _ndjson(entries))
        for item in attachments:
            archive.writestr(item["path"], item["_data"])
    return buffer.getvalue()


def _read_zip(data: bytes) -> tuple[dict, list[dict], zipfile.ZipFile]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ApiError.bad_request("备份包格式不正确") from error
    names = set(archive.namelist())
    if "manifest.json" not in names or "data.ndjson" not in names:
        raise ApiError.bad_request("备份包缺少 manifest.json 或 data.ndjson")
    try:
        manifest = json.loads(archive.read("manifest.json"))
    except ValueError as error:
        raise ApiError.bad_request("备份包 manifest 格式不正确") from error
    if manifest.get("format") != FORMAT or str(manifest.get("version")) != VERSION:
        raise ApiError.bad_request("不支持的备份包版本")
    entries: list[dict] = []
    for line in archive.read("data.ndjson").decode("utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except ValueError as error:
            raise ApiError.bad_request("备份数据格式不正确") from error
    return manifest, entries, archive


def _counts_of(entries: list[dict]) -> dict[str, int]:
    counts = {
        "projects": 0,
        "todos": 0,
        "commands": 0,
        "notes": 0,
        "skills": 0,
        "projectAgents": 0,
        "projectGit": 0,
    }
    mapping = {
        "project": "projects",
        "todo": "todos",
        "command": "commands",
        "note": "notes",
        "skill": "skills",
        "agents": "projectAgents",
        "git": "projectGit",
    }
    for entry in entries:
        key = mapping.get(entry.get("type"))
        if key:
            counts[key] += 1
    return counts


async def import_zip(
    session: AsyncSession, owner: str, data: bytes, replace: bool, storage: Storage
) -> dict[str, int]:
    manifest, entries, archive = _read_zip(data)
    declared = manifest.get("counts") or {}
    actual = _counts_of(entries)
    for key, count in actual.items():
        if key in declared and int(declared[key]) != count:
            raise ApiError.bad_request("备份包条数与 manifest 不一致")

    if replace:
        for model in (
            Todo, Note, QuickCommand, Skill, ProjectAgents, ProjectGitHistory, Project
        ):
            await session.execute(delete(model).where(model.owner == owner))
        await session.commit()

    # 附件先落盘，再把正文里的旧 URL 换成新地址
    url_map: dict[str, str] = {}
    attachments = manifest.get("attachments") or []
    if len(attachments) > MAX_ATTACHMENTS:
        raise ApiError.bad_request("附件数量超过上限")
    for item in attachments:
        path = item.get("path") or ""
        if path not in archive.namelist():
            continue
        payload = archive.read(path)
        if len(payload) > MAX_ATTACHMENT_BYTES:
            raise ApiError.bad_request("单个附件超过 32MB")
        filename = item.get("filename") or f"{uuid4().hex}"
        storage.write(f"uploads/{filename}", payload)
        url_map[str(item.get("url") or "")] = f"/uploads/{filename}"

    project_map: dict[str, str] = {}
    for entry in entries:
        if entry.get("type") != "project":
            continue
        record = entry.get("data") or {}
        old = str(record.get("name") or "")
        new = str(uuid4())
        if old:
            project_map[old] = new
        modules = [str(item) for item in record.get("modules") or []]
        if len(modules) > 20:
            raise ApiError.bad_request("项目标签数量超过上限")
        history = record.get("statusHistory") or []
        session.add(
            Project(
                name=new,
                owner=owner,
                title=str(record.get("title") or "")[:200],
                modules=modules,
                status=str(record.get("status") or "NOT_STARTED"),
                status_history=[
                    {
                        "status": item.get("status"),
                        "startedAt": item.get("startedAt"),
                    }
                    for item in history
                    if isinstance(item, dict)
                ],
                note=record.get("note"),
                links=[str(item) for item in record.get("links") or []],
                tags=[str(item) for item in record.get("tags") or []][:10],
                source="AGENT" if record.get("source") == "AGENT" else "USER",
                report_excluded=bool(record.get("reportExcluded")),
            )
        )
    await session.commit()

    todo_name_map: dict[str, str] = {}
    for entry in entries:
        if entry.get("type") != "todo":
            continue
        record = entry.get("data") or {}
        old = str(record.get("name") or "")
        new = str(uuid4())
        if old:
            todo_name_map[old] = new
        session.add(
            Todo(
                name=new,
                owner=owner,
                title=str(record.get("title") or "")[:200],
                detail=str(record.get("detail") or ""),
                priority=str(record.get("priority") or "MEDIUM"),
                project=project_map.get(str(record.get("project") or "")),
                module=record.get("module"),
                project_status=record.get("projectStatus"),
                reporter=record.get("reporter"),
                due_date=record.get("dueDate"),
                completed=bool(record.get("completed")),
                completed_at=parse_dt(record.get("completedAt")),
                dismissed=bool(record.get("dismissed")),
                dismissed_at=parse_dt(record.get("dismissedAt")),
                pinned=bool(record.get("pinned")),
                recurrence=str(record.get("recurrence") or "NONE"),
                source="AGENT" if record.get("source") == "AGENT" else "USER",
                created_at=parse_dt(record.get("createdAt")) or utcnow(),
            )
        )
    await session.commit()

    for entry in entries:
        kind = entry.get("type")
        record = entry.get("data") or {}
        if kind == "command":
            session.add(
                QuickCommand(
                    name=str(uuid4()),
                    owner=owner,
                    title=str(record.get("title") or "")[:200],
                    command=str(record.get("command") or ""),
                    note=record.get("note"),
                    category=record.get("category"),
                    project=project_map.get(str(record.get("project") or "")),
                    tags=[str(item) for item in record.get("tags") or []][:10],
                )
            )
        elif kind == "note":
            content = str(record.get("content") or "")
            for old_url, new_url in url_map.items():
                if old_url:
                    content = content.replace(old_url, new_url)
            session.add(
                Note(
                    name=str(uuid4()),
                    owner=owner,
                    title=str(record.get("title") or "")[:200],
                    content=content,
                    summary=record.get("summary"),
                    tags=[str(item) for item in record.get("tags") or []][:10],
                    project=project_map.get(str(record.get("project") or "")),
                    module=record.get("module"),
                    todos=[
                        todo_name_map.get(str(item), "")
                        for item in record.get("todos") or []
                        if todo_name_map.get(str(item))
                    ],
                    post=record.get("post"),
                )
            )
        elif kind == "skill":
            session.add(
                Skill(
                    name=str(uuid4()),
                    owner=owner,
                    title=str(record.get("title") or "")[:200],
                    slug=str(record.get("slug") or "")[:64],
                    description=record.get("description"),
                    content=str(record.get("content") or ""),
                    projects=[
                        project_map.get(str(item), "")
                        for item in record.get("projects") or []
                        if project_map.get(str(item))
                    ],
                    tags=[str(item) for item in record.get("tags") or []][:10],
                    files=record.get("files") or [],
                    source="AGENT" if record.get("source") == "AGENT" else "USER",
                )
            )
        elif kind == "agents":
            project = project_map.get(str(record.get("project") or ""))
            if project:
                session.add(
                    ProjectAgents(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        content=str(record.get("content") or ""),
                    )
                )
        elif kind == "git":
            project = project_map.get(str(record.get("project") or ""))
            if project:
                session.add(
                    ProjectGitHistory(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        commits=record.get("commits") or [],
                        imported_at=parse_dt(record.get("importedAt")) or utcnow(),
                    )
                )
    await session.commit()

    for entry in entries:
        if entry.get("type") == "settings":
            row = await session.scalar(
                select(WorkspaceSettings).where(WorkspaceSettings.owner == owner)
            )
            if row is None:
                session.add(WorkspaceSettings(owner=owner, data=entry.get("data") or {}))
            else:
                row.data = entry.get("data") or {}
        elif entry.get("type") == "noteTemplate":
            row = await session.scalar(
                select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
            )
            template = {
                "name": str((entry.get("data") or {}).get("name") or "").strip(),
                "content": str((entry.get("data") or {}).get("content") or "").strip(),
            }
            if not template["name"] or not template["content"]:
                continue
            if row is None:
                row = NoteTemplateSet(owner=owner, templates=[])
                session.add(row)
            row.templates = [*(row.templates or []), template]
    await session.commit()

    return {
        "todos": actual["todos"],
        "projects": actual["projects"],
        "commands": actual["commands"],
        "notes": actual["notes"],
        "skills": actual["skills"],
        "projectAgents": actual["projectAgents"],
        "projectGit": actual["projectGit"],
    }


def parse_dt(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def backup_filename() -> str:
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M")
    return f"personal-workspace-backup-{stamp}.zip"
