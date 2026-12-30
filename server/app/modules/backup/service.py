"""备份导出与导入。

包结构与插件 v2 一致：manifest.json + data.ndjson + attachments/。
导入时项目名整体重映射，避免和现有数据撞 name。
"""

import hashlib
import io
import json
import logging
import mimetypes
import re
import zipfile
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings as get_app_settings
from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore, LocalAttachmentStore
from app.core.storage import Storage
from app.modules.apis.models import ApiCallHistory, ApiRequest
from app.modules.apis.schemas import (
    ApiAuthConfig,
    ApiFormField,
    ApiRequestDocs,
    KeyValueItem,
    normalize_body_type,
    normalize_method,
)
from app.modules.apis.service import normalize_auth, normalize_form_fields, normalize_items
from app.modules.attachments import service as attachment_service
from app.modules.attachments.models import Attachment
from app.modules.backup import local_folders as project_local_folders
from app.modules.backup.models import WorkspaceBackup
from app.modules.backup.schemas import BackupCounts, BackupSnapshotView
from app.modules.commands.models import QuickCommand
from app.modules.commands.service import (
    list_commands,
)
from app.modules.diagrams.models import Diagram
from app.modules.notebook import transfer as notebook_transfer
from app.modules.notebook.models import (
    NotebookDiagram,
    NotebookFolder,
    NotebookItem,
    NotebookNote,
)
from app.modules.notes.models import Note, NoteTemplateSet
from app.modules.notes.service import list_notes
from app.modules.projects.models import Project, ProjectAgents, ProjectGitHistory
from app.modules.projects.schemas import ProjectEnvironmentAuth, default_environments
from app.modules.projects.service import REPORT_PROJECT_TAG, list_projects
from app.modules.projects.views import project_view
from app.modules.rag import service as rag
from app.modules.rag.models import Chunk
from app.modules.settings.models import WorkspaceSettings
from app.modules.settings.service import get_settings
from app.modules.skills.models import Skill
from app.modules.skills.service import list_skills, skill_view
from app.modules.todos.models import Todo
from app.modules.todos.service import list_todos
from app.modules.todos.views import todo_view
from app.modules.wiki.models import ProjectWiki, ProjectWikiState

logger = logging.getLogger(__name__)

FORMAT = "personal-workspace-backup"
VERSION = "2"
# 新附件 URL /attachments/{uuid}；兼容插件的 /upload/ 和本服务的 /uploads/
ATTACHMENT_PATTERN = re.compile(r"/attachments/([0-9a-fA-F-]{36})")
UPLOAD_PATTERN = re.compile(r"/uploads?/([A-Za-z0-9._-]+)")
MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024
MAX_ATTACHMENTS = 2000


def _ndjson(entries: list[dict]) -> str:
    return "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries)


def _replace_urls(text: str, url_map: dict[str, str]) -> str:
    """把正文里指向旧站点的附件地址替换成导入后的新地址。"""
    for old_url in sorted(url_map, key=len, reverse=True):
        if old_url:
            text = text.replace(old_url, url_map[old_url])
    return text


def _unique_upload_name(storage: Storage, raw: str | None) -> str:
    """导入附件时避免覆盖已有同名文件，冲突就加后缀。"""
    name = (raw or "").strip() or uuid4().hex
    if not storage.exists(f"uploads/{name}"):
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    suffix = uuid4().hex[:8]
    return f"{stem}-{suffix}.{ext}" if ext else f"{stem}-{suffix}"


async def _collect_attachments(
    session: AsyncSession,
    owner: str,
    notes: list[Note | NotebookNote],
    storage: Storage,
    store: AttachmentStore | None = None,
) -> tuple[list[dict], list[str]]:
    target = store or LocalAttachmentStore(storage)
    entries: list[dict] = []
    by_url: dict[str, dict] = {}
    by_attachment_id: dict[str, dict] = {}
    warnings: list[str] = []

    def add(
        url: str,
        filename: str,
        media_type: str,
        data: bytes,
        attachment_id: str | None = None,
        created_at=None,
        origin: str | None = None,
    ) -> None:
        if len(data) > MAX_ATTACHMENT_BYTES:
            warnings.append(f"附件过大已跳过：{filename}")
            return
        existing = by_attachment_id.get(attachment_id) if attachment_id else None
        if existing is not None:
            aliases = existing.setdefault("aliases", [])
            if url != existing["url"] and url not in aliases:
                aliases.append(url)
            by_url[url] = existing
            return
        if len(entries) >= MAX_ATTACHMENTS:
            warnings.append("附件数量超过上限，其余未导出")
            return
        digest = hashlib.sha256(data).hexdigest()
        item = {
            "path": f"attachments/{digest}",
            "url": url,
            "filename": filename,
            "mediaType": media_type,
            "size": len(data),
            "sha256": digest,
            "_data": data,
        }
        if attachment_id:
            item["attachmentId"] = attachment_id
        if created_at:
            item["createdAt"] = isoformat(created_at)
        if origin:
            item["origin"] = origin
        entries.append(item)
        by_url[url] = item
        if attachment_id:
            by_attachment_id[attachment_id] = item

    # 附件表里的全部附件都导出，避免未在正文引用的上传文件丢失
    rows = list(
        await session.scalars(
            select(Attachment)
            .where(Attachment.owner == owner)
            .order_by(Attachment.created_at.asc())
        )
    )
    for row in rows:
        url = attachment_service.url_of(row)
        if url in by_url:
            continue
        try:
            data = await attachment_service.read(target, row)
        except ApiError:
            warnings.append(f"附件文件缺失：{url}")
            continue
        add(
            url,
            row.filename,
            row.content_type,
            data,
            row.id,
            row.created_at,
            row.origin,
        )

    for note in notes:
        content = note.content or ""
        for attachment_id in ATTACHMENT_PATTERN.findall(content):
            url = f"/attachments/{attachment_id}"
            if url in by_url:
                continue
            row = await attachment_service.find(session, owner, attachment_id)
            if row is None:
                warnings.append(f"附件不存在：{url}")
                continue
            try:
                data = await attachment_service.read(target, row)
            except ApiError:
                warnings.append(f"附件文件缺失：{url}")
                continue
            add(
                url,
                row.filename,
                row.content_type,
                data,
                row.id,
                row.created_at,
                row.origin,
            )

        for filename in UPLOAD_PATTERN.findall(content):
            url = f"/uploads/{filename}"
            if url in by_url:
                continue
            row = await attachment_service.find_legacy(session, owner, filename)
            if row is not None:
                if row.id in by_attachment_id:
                    existing = by_attachment_id[row.id]
                    aliases = existing.setdefault("aliases", [])
                    if url != existing["url"] and url not in aliases:
                        aliases.append(url)
                    by_url[url] = existing
                    continue
                try:
                    data = await attachment_service.read(target, row)
                except ApiError:
                    warnings.append(f"附件文件缺失：{url}")
                    continue
                add(
                    url,
                    row.filename,
                    row.content_type,
                    data,
                    row.id,
                    row.created_at,
                    row.origin,
                )
                continue
            if not storage.exists(f"uploads/{filename}"):
                warnings.append(f"附件缺失：{filename}")
                continue
            data = storage.read(f"uploads/{filename}")
            add(
                url,
                filename,
                mimetypes.guess_type(filename)[0] or "application/octet-stream",
                data,
            )
    return entries, warnings


async def export_zip(
    session: AsyncSession,
    owner: str,
    storage: Storage,
    store: AttachmentStore | None = None,
    local_folders: list[dict] | None = None,
) -> bytes:
    projects = await list_projects(session, owner)
    todos, _ = await list_todos(session, owner, "", "ALL", "", 1, 10_000)
    commands = await list_commands(session, owner)
    api_requests = list(
        await session.scalars(select(ApiRequest).where(ApiRequest.owner == owner))
    )
    api_history = list(
        await session.scalars(
            select(ApiCallHistory)
            .where(ApiCallHistory.owner == owner)
            .order_by(ApiCallHistory.created_at.asc())
        )
    )
    work_notes = await list_notes(session, owner, "")
    study_notes = list(
        await session.scalars(
            select(NotebookNote).where(NotebookNote.owner == owner)
        )
    )
    notes = [*work_notes, *study_notes]
    work_diagrams = list(
        await session.scalars(select(Diagram).where(Diagram.owner == owner))
    )
    study_diagrams = list(
        await session.scalars(
            select(NotebookDiagram).where(NotebookDiagram.owner == owner)
        )
    )
    diagrams = [*work_diagrams, *study_diagrams]
    notebook_folders = list(
        await session.scalars(
            select(NotebookFolder)
            .where(NotebookFolder.owner == owner)
            .order_by(NotebookFolder.position.asc(), NotebookFolder.created_at.asc())
        )
    )
    notebook_items = list(
        await session.scalars(select(NotebookItem).where(NotebookItem.owner == owner))
    )
    # 内置技能是全局只读的，不进个人备份，避免每份备份背上 archify 整包
    skills = await list_skills(session, owner, "", "", include_builtin=False)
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
    wiki_pages = list(
        await session.scalars(
            select(ProjectWiki).where(ProjectWiki.owner == owner)
        )
    )
    wiki_states = list(
        await session.scalars(
            select(ProjectWikiState).where(ProjectWikiState.owner == owner)
        )
    )
    settings = await get_settings(session, owner)
    templates_row = await session.scalar(
        select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
    )

    attachments, warnings = await _collect_attachments(
        session, owner, notes, storage, store
    )
    entries: list[dict] = []
    for project in projects:
        data = project_view(project).model_dump(by_alias=True)
        data["createdAt"] = isoformat(project.created_at)
        data["updatedAt"] = isoformat(project.updated_at)
        entries.append({"type": "project", "data": data})
    for todo in todos:
        data = todo_view(todo).model_dump(by_alias=True)
        # 循环任务的系列标识不在 API 契约里，但备份必须保留，否则导入后无法续期
        data["seriesId"] = todo.series_id
        data["generatedFrom"] = todo.generated_from
        data["updatedAt"] = isoformat(todo.updated_at)
        entries.append({"type": "todo", "data": data})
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
                    "createdAt": isoformat(command.created_at),
                    "updatedAt": isoformat(command.updated_at),
                },
            }
        )
    for note in work_notes:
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
                    "purpose": "work",
                    "createdAt": isoformat(note.created_at),
                    "updatedAt": isoformat(note.updated_at),
                },
            }
        )
    for note in study_notes:
        entries.append(
            {
                "type": "note",
                "data": {
                    "name": note.name,
                    "title": note.title,
                    "content": note.content,
                    "summary": note.summary,
                    "purpose": "study",
                    "createdAt": isoformat(note.created_at),
                    "updatedAt": isoformat(note.updated_at),
                },
            }
        )
    for item in api_requests:
        entries.append(
            {
                "type": "apiRequest",
                "data": {
                    "name": item.name,
                    "title": item.title,
                    "project": item.project,
                    "groupName": item.group_name,
                    "method": item.method,
                    "url": item.url or "",
                    "environment": item.environment,
                    "params": list(item.params or []),
                    "headers": list(item.headers or []),
                    "bodyType": item.body_type or "none",
                    "body": item.body or "",
                    "formFields": list(item.form_fields or []),
                    "auth": dict(item.auth or {}),
                    "docs": dict(item.docs or {}),
                    "source": item.source or "MANUAL",
                    "sourceKey": item.source_key,
                    "sourceOrder": item.source_order,
                    "sourceUrl": item.source_url,
                    "createdAt": isoformat(item.created_at),
                    "updatedAt": isoformat(item.updated_at),
                },
            }
        )
    for item in api_history:
        entries.append(
            {
                "type": "apiHistory",
                "data": {
                    "name": item.name,
                    "project": item.project,
                    "requestName": item.request_name,
                    "title": item.title or "",
                    "method": item.method or "GET",
                    "url": item.url or "",
                    "environment": item.environment,
                    "snapshot": dict(item.snapshot or {}),
                    "statusCode": item.status_code,
                    "statusText": item.status_text or "",
                    "durationMs": item.duration_ms,
                    "sizeBytes": item.size_bytes,
                    "error": item.error,
                    "createdAt": isoformat(item.created_at),
                },
            }
        )
    for diagram in work_diagrams:
        entries.append(
            {
                "type": "diagram",
                "data": {
                    "name": diagram.name,
                    "title": diagram.title,
                    "scene": diagram.scene or "",
                    "project": diagram.project,
                    "module": diagram.module,
                    "todos": list(diagram.todos or []),
                    "purpose": "work",
                    "createdAt": isoformat(diagram.created_at),
                    "updatedAt": isoformat(diagram.updated_at),
                },
            }
        )
    for diagram in study_diagrams:
        entries.append(
            {
                "type": "diagram",
                "data": {
                    "name": diagram.name,
                    "title": diagram.title,
                    "scene": diagram.scene or "",
                    "purpose": "study",
                    "createdAt": isoformat(diagram.created_at),
                    "updatedAt": isoformat(diagram.updated_at),
                },
            }
        )
    for folder in notebook_folders:
        entries.append(
            {
                "type": "notebookFolder",
                "data": {
                    "id": folder.id,
                    "title": folder.title,
                    "parentId": folder.parent_id,
                    "position": folder.position,
                    "createdAt": isoformat(folder.created_at),
                    "updatedAt": isoformat(folder.updated_at),
                },
            }
        )
    for placement in notebook_items:
        entries.append(
            {
                "type": "notebookItem",
                "data": {
                    "kind": placement.kind,
                    "name": placement.name,
                    "folderId": placement.folder_id,
                    "updatedAt": isoformat(placement.updated_at),
                },
            }
        )
    for skill in skills:
        data = skill_view(skill)
        data["createdAt"] = isoformat(skill.created_at)
        data["updatedAt"] = isoformat(skill.updated_at)
        entries.append({"type": "skill", "data": data})
    for item in agents:
        entries.append(
            {
                "type": "agents",
                "data": {
                    "project": item.project,
                    "content": item.content,
                    "createdAt": isoformat(item.created_at),
                    "updatedAt": isoformat(item.updated_at),
                },
            }
        )
    for item in git_histories:
        entries.append(
            {
                "type": "git",
                "data": {
                    "project": item.project,
                    "repo": item.repo or "",
                    "importedAt": isoformat(item.imported_at),
                    "commits": list(item.commits or []),
                    "branches": list(item.branches or []),
                    "createdAt": isoformat(item.created_at),
                    "updatedAt": isoformat(item.updated_at),
                },
            }
        )
    for item in wiki_pages:
        entries.append(
            {
                "type": "wiki",
                "data": {
                    "project": item.project,
                    "slug": item.slug,
                    "title": item.title,
                    "kind": item.kind,
                    "module": item.module,
                    "summary": item.summary,
                    "html": item.html or "",
                    "repo": item.repo or "",
                    "revision": item.revision,
                    "generatedAt": isoformat(item.generated_at),
                    "createdAt": isoformat(item.created_at),
                    "updatedAt": isoformat(item.updated_at),
                },
            }
        )
    for item in wiki_states:
        entries.append(
            {
                "type": "wikiState",
                "data": {
                    "project": item.project,
                    "repo": item.repo or "",
                    "revision": item.revision or "",
                    "inventory": item.inventory or {},
                    "createdAt": isoformat(item.created_at),
                    "updatedAt": isoformat(item.updated_at),
                },
            }
        )
    entries.append({"type": "settings", "data": settings.model_dump(by_alias=True)})
    if templates_row is not None and templates_row.templates is not None:
        entries.append(
            {
                "type": "noteTemplateSet",
                "data": {"updatedAt": isoformat(templates_row.updated_at)},
            }
        )
        for template in templates_row.templates:
            entries.append({"type": "noteTemplate", "data": template})

    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "exportedAt": isoformat(utcnow()),
        # 对外可访问根地址，导入时用来还原绝对图片链接
        "baseUrl": get_app_settings().public_base_url.strip().rstrip("/"),
        "counts": {
            "projects": len(projects),
            "todos": len(todos),
            "commands": len(commands),
            "apiRequests": len(api_requests),
            "notes": len(notes),
            "diagrams": len(diagrams),
            "skills": len(skills),
            "projectAgents": len(agents),
            "projectGit": len(git_histories),
            "wiki": len(wiki_pages),
            "notebookFolders": len(notebook_folders),
            "notebookItems": len(notebook_items),
            "settings": 1,
            "noteTemplates": len(templates_row.templates or []) if templates_row else 0,
        },
        "attachments": [
            {key: value for key, value in item.items() if not key.startswith("_")}
            for item in attachments
        ],
        "warnings": warnings,
    }
    local_folders = local_folders or []
    if local_folders:
        manifest["localFolders"] = len(local_folders)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr("data.ndjson", _ndjson(entries))
        for item in attachments:
            archive.writestr(item["path"], item["_data"])
        if local_folders:
            records = []
            for index, folder in enumerate(local_folders):
                path = f"local_folders/{index}.zip"
                archive.writestr(path, folder["data"])
                record = {
                    key: value for key, value in folder.items() if key != "data"
                }
                record["name"] = folder.get("name") or "本地文件夹"
                record["file"] = path
                records.append(record)
            archive.writestr(
                "local_folders.json", json.dumps(records, ensure_ascii=False)
            )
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
        "apiRequests": 0,
        "notes": 0,
        "diagrams": 0,
        "skills": 0,
        "projectAgents": 0,
        "projectGit": 0,
        "wiki": 0,
        "notebookFolders": 0,
        "notebookItems": 0,
    }
    mapping = {
        "project": "projects",
        "todo": "todos",
        "command": "commands",
        "apiRequest": "apiRequests",
        "note": "notes",
        "diagram": "diagrams",
        "skill": "skills",
        "agents": "projectAgents",
        "git": "projectGit",
        "wiki": "wiki",
        "notebookFolder": "notebookFolders",
        "notebookItem": "notebookItems",
    }
    for entry in entries:
        key = mapping.get(entry.get("type"))
        if key:
            counts[key] += 1
    return counts


def _validate_entries(entries: list[dict]) -> None:
    """在清空现有数据前拦截明显的坏备份，避免清空后才发现无法导入。"""
    for entry in entries:
        if entry.get("type") != "project":
            continue
        modules = (entry.get("data") or {}).get("modules") or []
        if not isinstance(modules, list):
            raise ApiError.bad_request("项目标签格式不正确")
        if len(modules) > 20:
            raise ApiError.bad_request("项目标签数量超过上限")


def _prepare_zip(
    data: bytes,
) -> tuple[
    dict,
    list[dict],
    zipfile.ZipFile,
    list[tuple[dict, bytes]],
    dict[str, int],
]:
    """完整校验备份包并返回解析结果；任何校验错误都在改动数据库前抛出。"""
    manifest, entries, archive = _read_zip(data)
    declared = manifest.get("counts") or {}
    actual = _counts_of(entries)
    for key, count in actual.items():
        if key in declared and int(declared[key]) != count:
            raise ApiError.bad_request("备份包条数与 manifest 不一致")

    # 附件先完整校验，再执行 replace；否则可能清空数据后才发现包有问题
    attachments = manifest.get("attachments") or []
    if len(attachments) > MAX_ATTACHMENTS:
        raise ApiError.bad_request("附件数量超过上限")
    prepared: list[tuple[dict, bytes]] = []
    for item in attachments:
        path = item.get("path") or ""
        if path not in archive.namelist():
            continue
        payload = archive.read(path)
        if len(payload) > MAX_ATTACHMENT_BYTES:
            raise ApiError.bad_request("单个附件超过 32MB")
        digest = item.get("sha256")
        if digest and hashlib.sha256(payload).hexdigest() != str(digest).lower():
            raise ApiError.bad_request("附件校验失败")
        prepared.append((item, payload))

    _validate_entries(entries)
    return manifest, entries, archive, prepared, actual


async def _restore_project_folder(
    session: AsyncSession,
    storage: Storage,
    owner: str,
    record: dict,
    payload: bytes,
    project_map: dict[str, str],
) -> None:
    new_project_name = project_map.get(str(record.get("project") or ""))
    if not new_project_name:
        return
    project = await session.get(Project, new_project_name)
    if project is None:
        return
    repos = [dict(item) for item in (project.repos or []) if isinstance(item, dict)]
    if not repos:
        return
    repo_id = str(record.get("repoId") or "")
    repo = next(
        (item for item in repos if str(item.get("id") or "") == repo_id), None
    )
    if repo is None:
        if len(repos) != 1:
            return
        repo = repos[0]
    project_title = str(record.get("projectTitle") or project.title or "")
    project_dir = (
        project_local_folders.safe_dir_name(project_title, new_project_name[:8])
        + "-"
        + new_project_name[:8]
    )
    repo_dir = project_local_folders.safe_dir_name(
        str(repo.get("name") or ""), str(repo.get("id") or "repo")
    )
    target = storage.resolve("imported-repos", owner, project_dir, repo_dir)
    if not project_local_folders.extract_project_folder(payload, target):
        return
    repo["localPath"] = str(target)
    project.repos = repos
    await session.commit()


async def _import_zip_payload(
    session: AsyncSession,
    owner: str,
    data: bytes,
    replace: bool,
    storage: Storage,
    store: AttachmentStore | None = None,
    prepared_zip: tuple[
        dict,
        list[dict],
        zipfile.ZipFile,
        list[tuple[dict, bytes]],
        dict[str, int],
    ]
    | None = None,
) -> dict[str, int]:
    target = store or LocalAttachmentStore(storage)
    if prepared_zip is None:
        prepared_zip = _prepare_zip(data)
    manifest, entries, archive, prepared, actual = prepared_zip

    if replace:
        for model in (
            Todo,
            Note,
            NotebookNote,
            Diagram,
            NotebookDiagram,
            ApiCallHistory,
            ApiRequest,
            QuickCommand,
            Skill,
            ProjectAgents,
            ProjectGitHistory,
            ProjectWiki,
            ProjectWikiState,
            NoteTemplateSet,
            Attachment,
            Chunk,
            NotebookItem,
            NotebookFolder,
            Project,
        ):
            await session.execute(delete(model).where(model.owner == owner))
        await session.commit()

    # 附件落盘，再把正文里的旧 URL 换成新地址；新附件进内容寻址存储，旧格式仍写 uploads/
    url_map: dict[str, str] = {}
    for item, payload in prepared:
        urls = [str(item.get("url") or "")]
        urls.extend(str(alias) for alias in (item.get("aliases") or []) if alias)
        urls = [url for url in urls if url]
        url = urls[0] if urls else ""
        if item.get("attachmentId") or url.startswith("/attachments/"):
            row = await attachment_service.save(
                session,
                owner,
                target,
                str(item.get("filename") or "attachment"),
                item.get("mediaType"),
                payload,
                origin="LEGACY" if item.get("origin") == "LEGACY" else "USER",
                created_at=parse_dt(item.get("createdAt")),
                strict=False,
            )
            new_url = attachment_service.url_of(row)
            for old_url in urls:
                url_map[old_url] = new_url
            continue
        filename = _unique_upload_name(storage, item.get("filename"))
        storage.write(f"uploads/{filename}", payload)
        url_map[url] = f"/uploads/{filename}"
    # 正文里可能是「旧站点 + 旧路径」的绝对地址，一并映射
    base_url = str(manifest.get("baseUrl") or "").strip().rstrip("/")
    if base_url:
        for old_url, new_url in list(url_map.items()):
            if old_url.startswith("/"):
                url_map[f"{base_url}{old_url}"] = new_url

    project_map: dict[str, str] = {}
    project_repos: dict[str, list[dict]] = {}
    for entry in entries:
        if entry.get("type") != "project":
            continue
        record = entry.get("data") or {}
        old = str(record.get("name") or "")
        new = str(uuid4())
        if old:
            project_map[old] = new
        repos = [
            item
            for item in record.get("repos") or []
            if isinstance(item, dict) and str(item.get("id") or "").strip()
        ][:10]
        project_repos[new] = repos
        modules = [str(item) for item in record.get("modules") or []]
        history = record.get("statusHistory") or []
        note = record.get("note")
        if note is not None:
            note = _replace_urls(str(note), url_map)
        created_at = parse_dt(record.get("createdAt")) or utcnow()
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
                note=note,
                environments=_import_environments(record),
                swagger_url=str(record.get("swaggerUrl") or "").strip()[:2048] or None,
                repos=project_repos.get(new, []),
                tags=_import_project_tags(record),
                source="AGENT" if record.get("source") == "AGENT" else "USER",
                created_at=created_at,
                updated_at=parse_dt(record.get("updatedAt")) or created_at,
            )
        )
    await session.commit()

    todo_name_map: dict[str, str] = {}
    note_name_map: dict[str, str] = {}
    diagram_name_map: dict[str, str] = {}
    api_request_map: dict[str, str] = {}
    generated_from: dict[str, str] = {}
    for entry in entries:
        if entry.get("type") != "todo":
            continue
        record = entry.get("data") or {}
        old = str(record.get("name") or "")
        new = str(uuid4())
        if old:
            todo_name_map[old] = new
        source_name = record.get("generatedFrom")
        if source_name:
            generated_from[new] = str(source_name)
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
                series_id=record.get("seriesId"),
                source="AGENT" if record.get("source") == "AGENT" else "USER",
                created_at=parse_dt(record.get("createdAt")) or utcnow(),
                updated_at=parse_dt(record.get("updatedAt")) or utcnow(),
            )
        )
    await session.commit()

    # generatedFrom 指向上一期待办，name 已重映射，这里补回新 name
    if generated_from:
        for todo in await session.scalars(
            select(Todo).where(Todo.name.in_(list(generated_from)))
        ):
            mapped = todo_name_map.get(generated_from[todo.name])
            if mapped:
                todo.generated_from = mapped
        await session.commit()

    for entry in entries:
        kind = entry.get("type")
        record = entry.get("data") or {}
        if kind == "command":
            command_created = parse_dt(record.get("createdAt")) or utcnow()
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
                    created_at=command_created,
                    updated_at=parse_dt(record.get("updatedAt")) or command_created,
                )
            )
        elif kind == "note":
            content = _replace_urls(str(record.get("content") or ""), url_map)
            old_note_name = str(record.get("name") or "")
            new_note_name = str(uuid4())
            if old_note_name:
                note_name_map[old_note_name] = new_note_name
            note_created = parse_dt(record.get("createdAt")) or utcnow()
            note_updated = parse_dt(record.get("updatedAt")) or note_created
            if record.get("purpose") == "study":
                session.add(
                    NotebookNote(
                        name=new_note_name,
                        owner=owner,
                        title=str(record.get("title") or "")[:200],
                        content=content,
                        summary=record.get("summary"),
                        created_at=note_created,
                        updated_at=note_updated,
                    )
                )
            else:
                session.add(
                    Note(
                        name=new_note_name,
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
                        created_at=note_created,
                        updated_at=note_updated,
                    )
                )
        elif kind == "apiRequest":
            old_request_name = str(record.get("name") or "")
            new_request_name = str(uuid4())
            if old_request_name:
                api_request_map[old_request_name] = new_request_name
            session.add(
                ApiRequest(
                    name=new_request_name,
                    owner=owner,
                    title=str(record.get("title") or "")[:200],
                    project=project_map.get(str(record.get("project") or "")),
                    group_name=str(record.get("groupName") or "")[:32] or None,
                    environment=record.get("environment") or None,
                    method=_import_method(record.get("method")),
                    url=str(record.get("url") or "")[:4096],
                    params=_import_kv(record.get("params")),
                    headers=_import_kv(record.get("headers")),
                    body_type=_import_body_type(record.get("bodyType")),
                    body=str(record.get("body") or "")[:200_000],
                    form_fields=_import_form_fields(record.get("formFields")),
                    auth=_import_auth(record.get("auth")),
                    docs=_import_docs(record.get("docs")),
                    source="SWAGGER" if record.get("source") == "SWAGGER" else "MANUAL",
                    source_key=str(record.get("sourceKey") or "")[:255] or None,
                    source_order=(
                        record.get("sourceOrder")
                        if isinstance(record.get("sourceOrder"), int)
                        and not isinstance(record.get("sourceOrder"), bool)
                        and record.get("sourceOrder") >= 0
                        else None
                    ),
                    source_url=str(record.get("sourceUrl") or "")[:2048] or None,
                    created_at=parse_dt(record.get("createdAt")) or utcnow(),
                    updated_at=parse_dt(record.get("updatedAt")) or utcnow(),
                )
            )
        elif kind == "apiHistory":
            old_request_name = str(record.get("requestName") or "")
            snapshot = record.get("snapshot")
            history_created = parse_dt(record.get("createdAt")) or utcnow()
            status_code = record.get("statusCode")
            session.add(
                ApiCallHistory(
                    name=str(uuid4()),
                    owner=owner,
                    project=project_map.get(str(record.get("project") or "")),
                    request_name=(
                        api_request_map.get(old_request_name)
                        if old_request_name
                        else None
                    ),
                    title=str(record.get("title") or "")[:200],
                    method=_import_method(record.get("method")),
                    url=str(record.get("url") or "")[:4096],
                    environment=record.get("environment") or None,
                    snapshot=snapshot if isinstance(snapshot, dict) else {},
                    status_code=(
                        status_code
                        if isinstance(status_code, int)
                        and not isinstance(status_code, bool)
                        else None
                    ),
                    status_text=str(record.get("statusText") or "")[:100],
                    duration_ms=(
                        record.get("durationMs")
                        if isinstance(record.get("durationMs"), int)
                        and not isinstance(record.get("durationMs"), bool)
                        else None
                    ),
                    size_bytes=(
                        record.get("sizeBytes")
                        if isinstance(record.get("sizeBytes"), int)
                        and not isinstance(record.get("sizeBytes"), bool)
                        else None
                    ),
                    error=str(record.get("error")) if record.get("error") is not None else None,
                    created_at=history_created,
                )
            )
        elif kind == "diagram":
            old_diagram_name = str(record.get("name") or "")
            new_diagram_name = str(uuid4())
            if old_diagram_name:
                diagram_name_map[old_diagram_name] = new_diagram_name
            scene = _replace_urls(str(record.get("scene") or ""), url_map)
            diagram_created = parse_dt(record.get("createdAt")) or utcnow()
            diagram_updated = parse_dt(record.get("updatedAt")) or diagram_created
            if record.get("purpose") == "study":
                session.add(
                    NotebookDiagram(
                        name=new_diagram_name,
                        owner=owner,
                        title=str(record.get("title") or "")[:200],
                        scene=scene,
                        created_at=diagram_created,
                        updated_at=diagram_updated,
                    )
                )
            else:
                session.add(
                    Diagram(
                        name=new_diagram_name,
                        owner=owner,
                        title=str(record.get("title") or "")[:200],
                        scene=scene,
                        project=project_map.get(str(record.get("project") or "")),
                        module=record.get("module"),
                        todos=[
                            todo_name_map.get(str(item), "")
                            for item in record.get("todos") or []
                            if todo_name_map.get(str(item))
                        ],
                        created_at=diagram_created,
                        updated_at=diagram_updated,
                    )
                )
        elif kind == "skill":
            skill_created = parse_dt(record.get("createdAt")) or utcnow()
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
                    created_at=skill_created,
                    updated_at=parse_dt(record.get("updatedAt")) or skill_created,
                )
            )
        elif kind == "agents":
            project = project_map.get(str(record.get("project") or ""))
            if project:
                agent_created = parse_dt(record.get("createdAt")) or utcnow()
                session.add(
                    ProjectAgents(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        content=_replace_urls(str(record.get("content") or ""), url_map),
                        created_at=agent_created,
                        updated_at=parse_dt(record.get("updatedAt")) or agent_created,
                    )
                )
        elif kind == "git":
            project = project_map.get(str(record.get("project") or ""))
            if project:
                repo = str(record.get("repo") or "")
                repos = project_repos.get(project) or []
                if not repo and repos:
                    repo = str(repos[0].get("id") or "")
                git_created = parse_dt(record.get("createdAt")) or utcnow()
                session.add(
                    ProjectGitHistory(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        repo=repo,
                        commits=record.get("commits") or [],
                        branches=record.get("branches") or [],
                        imported_at=parse_dt(record.get("importedAt")) or utcnow(),
                        created_at=git_created,
                        updated_at=parse_dt(record.get("updatedAt")) or git_created,
                    )
                )
        elif kind == "wiki":
            project = project_map.get(str(record.get("project") or ""))
            slug = str(record.get("slug") or "").strip()[:64]
            if project and slug:
                wiki_created = parse_dt(record.get("createdAt")) or utcnow()
                session.add(
                    ProjectWiki(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        slug=slug,
                        title=str(record.get("title") or "")[:200],
                        kind=str(record.get("kind") or "module")[:16],
                        module=record.get("module"),
                        summary=record.get("summary"),
                        html=_replace_urls(str(record.get("html") or ""), url_map),
                        repo=str(record.get("repo") or "") or None,
                        revision=record.get("revision"),
                        generated_at=parse_dt(record.get("generatedAt")) or utcnow(),
                        created_at=wiki_created,
                        updated_at=parse_dt(record.get("updatedAt")) or wiki_created,
                    )
                )
        elif kind == "wikiState":
            project = project_map.get(str(record.get("project") or ""))
            if project:
                state_created = parse_dt(record.get("createdAt")) or utcnow()
                inventory = record.get("inventory")
                session.add(
                    ProjectWikiState(
                        name=str(uuid4()),
                        owner=owner,
                        project=project,
                        repo=str(record.get("repo") or "")[:64],
                        revision=str(record.get("revision") or "")[:64],
                        inventory=inventory if isinstance(inventory, dict) else {},
                        created_at=state_created,
                        updated_at=parse_dt(record.get("updatedAt")) or state_created,
                    )
                )
    await session.commit()

    folder_map: dict[str, str] = {}
    imported_folders: list[tuple[NotebookFolder, str | None]] = []
    for entry in entries:
        if entry.get("type") != "notebookFolder":
            continue
        record = entry.get("data") or {}
        old_id = str(record.get("id") or "")
        folder_created = parse_dt(record.get("createdAt")) or utcnow()
        folder = NotebookFolder(
            id=str(uuid4()),
            owner=owner,
            title=str(record.get("title") or "未命名文件夹")[:100],
            parent_id=None,
            position=int(record.get("position") or 0),
            created_at=folder_created,
            updated_at=parse_dt(record.get("updatedAt")) or folder_created,
        )
        if old_id:
            folder_map[old_id] = folder.id
        imported_folders.append((folder, record.get("parentId")))
        session.add(folder)
    if imported_folders:
        await session.flush()
        for folder, old_parent in imported_folders:
            if old_parent:
                folder.parent_id = folder_map.get(str(old_parent))
        await session.commit()
    for entry in entries:
        if entry.get("type") != "notebookItem":
            continue
        record = entry.get("data") or {}
        kind = str(record.get("kind") or "")
        folder_id = folder_map.get(str(record.get("folderId") or ""))
        if kind == "note":
            mapped_name = note_name_map.get(str(record.get("name") or ""))
        elif kind == "diagram":
            mapped_name = diagram_name_map.get(str(record.get("name") or ""))
        else:
            continue
        if mapped_name and folder_id:
            session.add(
                NotebookItem(
                    owner=owner,
                    kind=kind,
                    name=mapped_name,
                    folder_id=folder_id,
                    updated_at=parse_dt(record.get("updatedAt")) or utcnow(),
                )
            )
    await session.commit()

    imported_templates: list[dict] = []
    has_template_set = False
    template_updated_at = None
    for entry in entries:
        if entry.get("type") == "settings":
            row = await session.scalar(
                select(WorkspaceSettings).where(WorkspaceSettings.owner == owner)
            )
            if row is None:
                session.add(WorkspaceSettings(owner=owner, data=entry.get("data") or {}))
            else:
                row.data = entry.get("data") or {}
        elif entry.get("type") == "noteTemplateSet":
            has_template_set = True
            template_updated_at = parse_dt((entry.get("data") or {}).get("updatedAt"))
        elif entry.get("type") == "noteTemplate":
            template = {
                "name": str((entry.get("data") or {}).get("name") or "").strip(),
                "content": str((entry.get("data") or {}).get("content") or "").strip(),
            }
            if not template["name"] or not template["content"]:
                continue
            imported_templates.append(template)
    # 模板是整体替换语义，和插件一致；追加会让重复导入不断产生重复模板
    if has_template_set or imported_templates:
        row = await session.scalar(
            select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
        )
        if row is None:
            row = NoteTemplateSet(owner=owner, templates=imported_templates)
            session.add(row)
        else:
            row.templates = imported_templates
        if template_updated_at:
            row.updated_at = template_updated_at
    await session.commit()

    # 备份里选带的关联本地文件夹：项目目录还原到数据目录并关联回项目；笔记目录与旧备份还原为笔记页云端文件夹
    if "local_folders.json" in archive.namelist():
        try:
            local_records = json.loads(archive.read("local_folders.json"))
        except ValueError:
            local_records = []
        if isinstance(local_records, list):
            for record in local_records:
                if not isinstance(record, dict):
                    continue
                entry_path = str(record.get("file") or "")
                if not entry_path or entry_path not in archive.namelist():
                    continue
                payload = archive.read(entry_path)
                if record.get("kind") == "project":
                    try:
                        await _restore_project_folder(
                            session, storage, owner, record, payload, project_map
                        )
                    except Exception:  # noqa: BLE001 - 单个文件夹损坏不阻塞主备份恢复
                        logger.exception("恢复项目本地文件夹失败：%s", record.get("name"))
                    continue
                display_name = str(record.get("name") or "本地文件夹")
                try:
                    await notebook_transfer.import_file(
                        session,
                        owner,
                        f"{display_name}.zip",
                        payload,
                        storage=storage,
                        store=target,
                    )
                except Exception:  # noqa: BLE001 - 本地文件夹损坏不阻塞主备份恢复
                    continue

    # 检索索引是派生数据：导入后重建，避免保留旧条目的分块
    try:
        await rag.reindex_all(session, owner)
    except Exception:  # noqa: BLE001 - 索引失败不影响主备份恢复
        logger.exception("备份导入后重建检索索引失败")

    return {
        "todos": actual["todos"],
        "projects": actual["projects"],
        "commands": actual["commands"],
        "apiRequests": actual["apiRequests"],
        "notes": actual["notes"],
        "diagrams": actual["diagrams"],
        "skills": actual["skills"],
        "projectAgents": actual["projectAgents"],
        "projectGit": actual["projectGit"],
        "wiki": actual["wiki"],
    }


async def import_zip(
    session: AsyncSession,
    owner: str,
    data: bytes,
    replace: bool,
    storage: Storage,
    store: AttachmentStore | None = None,
    *,
    backup_first: bool = True,
) -> dict[str, int]:
    prepared_zip = _prepare_zip(data) if replace else None
    safety_name = ""
    if replace and backup_first:
        # 覆盖导入前自动留一份快照；中途失败会用它自动恢复
        safety = await create_snapshot(session, owner, storage, "PRE_RESTORE", store)
        safety_name = safety.name
    try:
        return await _import_zip_payload(
            session,
            owner,
            data,
            replace,
            storage,
            store,
            prepared_zip=prepared_zip,
        )
    except Exception:
        await session.rollback()
        if safety_name:
            try:
                await _import_zip_payload(
                    session,
                    owner,
                    storage.read(_snapshot_relative(safety_name)),
                    True,
                    storage,
                    store,
                )
            except Exception:  # noqa: BLE001 - 恢复失败时保留快照供手动恢复
                logger.exception("覆盖导入失败后自动恢复快照失败：%s", safety_name)
        raise


def _import_form_fields(value) -> list[dict]:
    items: list[ApiFormField] = []
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            try:
                items.append(
                    ApiFormField(
                        key=str(item.get("key") or "")[:256],
                        value=str(item.get("value") or "")[:8000],
                        enabled=bool(item.get("enabled", True)),
                        kind=str(item.get("kind") or "text"),
                        description=str(item.get("description") or "")[:4000],
                    )
                )
            except ValueError:
                continue
    return normalize_form_fields(items)


def _import_auth(value) -> dict:
    if not isinstance(value, dict):
        return normalize_auth(None)
    try:
        auth = ApiAuthConfig(
            type=str(value.get("type") or "none")[:16],
            token=str(value.get("token") or "")[:4000],
            username=str(value.get("username") or "")[:256],
            password=str(value.get("password") or "")[:512],
            key=str(value.get("key") or "")[:256],
            value=str(value.get("value") or "")[:4000],
            location=str(value.get("location") or "header")[:10],
        )
    except ValueError:
        return normalize_auth(None)
    return normalize_auth(auth)


def _import_project_tags(record: dict) -> list[str]:
    tags = [str(item) for item in record.get("tags") or []][:10]
    # 兼容旧备份：旧版用 reportExcluded 表示是否进入报告，这里换算成「工作」标签
    if "reportExcluded" not in record:
        return tags
    if record.get("reportExcluded"):
        if not tags:
            tags.append("个人")
    elif REPORT_PROJECT_TAG not in tags and len(tags) < 10:
        tags.append(REPORT_PROJECT_TAG)
    return tags


def _import_environments(record: dict) -> list[dict]:
    raw = record.get("environments")
    result: list[dict] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()[:32]
            if not name:
                continue
            raw_variables = item.get("variables")
            variables: list[dict] = []
            if isinstance(raw_variables, list):
                for variable in raw_variables:
                    if not isinstance(variable, dict):
                        continue
                    var_key = str(variable.get("key") or "").strip()[:64]
                    if not var_key or any(row["key"] == var_key for row in variables):
                        continue
                    variables.append(
                        {"key": var_key, "value": str(variable.get("value") or "")[:2000]}
                    )
                    if len(variables) >= 50:
                        break
            raw_auth = item.get("auth")
            try:
                auth = ProjectEnvironmentAuth(
                    **(raw_auth if isinstance(raw_auth, dict) else {})
                )
            except (TypeError, ValueError):
                auth = ProjectEnvironmentAuth()
            result.append(
                {
                    "name": name,
                    "url": str(item.get("url") or "").strip()[:2000],
                    "variables": variables,
                    "auth": auth.model_dump(by_alias=True),
                }
            )
            if len(result) >= 10:
                break
    if result:
        return result
    environments = default_environments()
    legacy = record.get("links")
    if isinstance(legacy, list):
        for index, link in enumerate(legacy):
            text = str(link or "").strip()
            if text:
                environments.append(
                    {
                        "name": f"原链接 {index + 1}",
                        "url": text[:2000],
                        "variables": [],
                        "auth": ProjectEnvironmentAuth().model_dump(by_alias=True),
                    }
                )
    return environments[:10]


def _import_method(value) -> str:
    try:
        return normalize_method(str(value or "GET"))
    except ValueError:
        return "GET"


def _import_body_type(value) -> str:
    try:
        return normalize_body_type(str(value or "none"))
    except ValueError:
        return "none"


def _import_kv(value) -> list[dict]:
    items: list[KeyValueItem] = []
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            items.append(
                KeyValueItem(
                    key=str(item.get("key") or "")[:256],
                    value=str(item.get("value") or "")[:8000],
                    enabled=bool(item.get("enabled", True)),
                    description=str(item.get("description") or "")[:4000],
                )
            )
    return normalize_items(items)


def _import_docs(value) -> dict:
    if not isinstance(value, dict):
        return {}
    try:
        return ApiRequestDocs.model_validate(value).model_dump()
    except ValueError:
        return {}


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

SNAPSHOT_KINDS = {"MANUAL", "AUTO", "PRE_RESTORE"}


def snapshot_filename() -> str:
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    return f"personal-workspace-backup-{stamp}.zip"


def _snapshot_relative(name: str) -> str:
    return f"backups/{name}.zip"


def _counts_from_zip(payload: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    counts = manifest.get("counts") or {}
    return counts if isinstance(counts, dict) else {}


def snapshot_view(snapshot: WorkspaceBackup) -> BackupSnapshotView:
    return BackupSnapshotView(
        name=snapshot.name,
        filename=snapshot.filename,
        kind=snapshot.kind,
        size=snapshot.size,
        counts=BackupCounts(**(snapshot.counts or {})),
        created_at=isoformat(snapshot.created_at) or "",
    )


async def create_snapshot(
    session: AsyncSession,
    owner: str,
    storage: Storage,
    kind: str = "MANUAL",
    store: AttachmentStore | None = None,
) -> WorkspaceBackup:
    if kind not in SNAPSHOT_KINDS:
        raise ValueError("未知的备份类型")
    payload = await export_zip(session, owner, storage, store)
    name = str(uuid4())
    storage.write(_snapshot_relative(name), payload)
    snapshot = WorkspaceBackup(
        name=name,
        owner=owner,
        filename=snapshot_filename(),
        kind=kind,
        size=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        counts=_counts_from_zip(payload),
        created_at=utcnow(),
    )
    session.add(snapshot)
    await session.commit()
    await session.refresh(snapshot)
    return snapshot


async def list_snapshots(
    session: AsyncSession, owner: str
) -> list[WorkspaceBackup]:
    result = await session.scalars(
        select(WorkspaceBackup)
        .where(WorkspaceBackup.owner == owner)
        .order_by(WorkspaceBackup.created_at.desc(), WorkspaceBackup.name.desc())
    )
    return list(result)


async def get_snapshot(
    session: AsyncSession, owner: str, name: str
) -> WorkspaceBackup:
    snapshot = await session.scalar(
        select(WorkspaceBackup).where(
            WorkspaceBackup.owner == owner, WorkspaceBackup.name == name
        )
    )
    if snapshot is None:
        raise ApiError.not_found()
    return snapshot


def read_snapshot(storage: Storage, snapshot: WorkspaceBackup) -> bytes:
    relative = _snapshot_relative(snapshot.name)
    if not storage.exists(relative):
        raise ApiError(404, "BACKUP_FILE_MISSING", "备份文件不存在")
    return storage.read(relative)


async def delete_snapshot(
    session: AsyncSession, owner: str, name: str, storage: Storage
) -> None:
    snapshot = await get_snapshot(session, owner, name)
    relative = _snapshot_relative(snapshot.name)
    await session.delete(snapshot)
    await session.commit()
    storage.delete(relative)


async def restore_snapshot(
    session: AsyncSession,
    owner: str,
    name: str,
    storage: Storage,
    *,
    replace: bool = True,
    backup_first: bool = True,
    store: AttachmentStore | None = None,
) -> dict:
    snapshot = await get_snapshot(session, owner, name)
    payload = read_snapshot(storage, snapshot)
    # 先校验备份包，避免生成「恢复前备份」后才发现包损坏
    _, entries, _ = _read_zip(payload)
    _validate_entries(entries)
    return await import_zip(
        session, owner, payload, replace, storage, store, backup_first=backup_first
    )


async def prune_auto_snapshots(
    session: AsyncSession, owner: str, storage: Storage, keep: int
) -> int:
    """只清理自动备份，手动和恢复前备份不自动删除。"""
    keep = max(1, keep)
    rows = await list_snapshots(session, owner)
    autos = [row for row in rows if row.kind == "AUTO"]
    stale = autos[keep:]
    if not stale:
        return 0
    for snapshot in stale:
        await session.delete(snapshot)
    await session.commit()
    for snapshot in stale:
        try:
            storage.delete(_snapshot_relative(snapshot.name))
        except OSError:
            pass
    return len(stale)
