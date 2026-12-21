"""笔记树导入导出：Markdown、Excalidraw 与带文件夹树的 ZIP 包。

ZIP 结构：文件夹即目录，笔记为 `.md`，图为 `.excalidraw`；正文引用的图片/附件
放在 `__notebook_assets__/` 并用相对路径链接。导入时忽略其他文件，只还原
Markdown / Excalidraw 与 Markdown 中引用的图片。
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import mimetypes
import os
import posixpath
import re
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore, LocalAttachmentStore
from app.core.storage import Storage
from app.modules.attachments import service as attachment_service
from app.modules.notebook import service as notebook_service
from app.modules.notebook.models import NotebookDiagram, NotebookFolder, NotebookNote
from app.modules.notebook.schemas import NotebookImportResult

MAX_IMPORT_BYTES = 100 * 1024 * 1024
MAX_ZIP_FILES = 2000
MAX_ZIP_UNCOMPRESSED = 200 * 1024 * 1024
MAX_NOTE_CHARS = 200_000
MAX_SCENE_CHARS = 6_000_000
MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024
ASSET_DIR = "__notebook_assets__"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico", ".avif"}
MAX_WARNINGS = 20

ATTACHMENT_PATTERN = re.compile(r"/attachments/([0-9a-fA-F-]{36})")
UPLOAD_PATTERN = re.compile(r"/uploads?/([A-Za-z0-9._-]+)")
MD_IMAGE_RE = re.compile(r"(!\[[^\]]*\]\(\s*)(<[^>]+>|[^)\s]+)([^)]*\))")
HTML_IMG_RE = re.compile(r"(<img\b[^>]*?\bsrc=)([\"'])(.*?)\2", re.I)
DATA_IMAGE_RE = re.compile(
    r"data:image/(png|jpe?g|gif|webp|bmp|svg\+xml);base64,([A-Za-z0-9+/=]+)", re.I
)
EXCALIDRAW_FENCE_RE = re.compile(
    r"(```[ \t]*excalidraw[ \t]*\r?\n)(.*?)(\r?\n```)", re.I | re.S
)
UNSAFE_NAME_RE = re.compile(r'[<>:"/\\|?*()\[\]#%\x00-\x1f]')
SPACE_RE = re.compile(r"\s+")


def content_disposition(filename: str) -> str:
    fallback = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("_") or "download"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


def export_filename() -> str:
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M")
    return f"notebook-export-{stamp}.zip"


def _safe_name(raw: str, fallback: str) -> str:
    value = SPACE_RE.sub(" ", (raw or "").strip())
    value = UNSAFE_NAME_RE.sub("_", value).strip(" .")
    return (value[:100] or fallback)


def _unique_name(base: str, ext: str, used: set[str]) -> str:
    candidate = f"{base}{ext}"
    index = 1
    while candidate.lower() in used:
        index += 1
        candidate = f"{base} ({index}){ext}"
    used.add(candidate.lower())
    return candidate


def _warn(result: NotebookImportResult, message: str) -> None:
    if len(result.warnings) < MAX_WARNINGS:
        result.warnings.append(message)
    elif len(result.warnings) == MAX_WARNINGS:
        result.warnings.append("更多提示已省略")


def _is_image(filename: str, content_type: str | None = None) -> bool:
    if content_type and content_type.lower().startswith("image/"):
        return True
    suffix = Path(filename).suffix.lower()
    return suffix in IMAGE_SUFFIXES or (mimetypes.guess_type(filename)[0] or "").startswith("image/")


def _md_destination(path: str) -> str:
    return path.replace("%", "%25").replace(" ", "%20")


def _stem(filename: str, fallback: str, max_length: int) -> str:
    name = PurePosixPath(filename).name
    lower = name.lower()
    for suffix in (".excalidraw.json", ".excalidraw", ".markdown", ".md"):
        if lower.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return (name.strip() or fallback)[:max_length]


def _image_urls_of(content: str) -> list[tuple[str, str, str]]:
    """返回正文里引用的工作台图片链接：url, 文件名, content_type（仅图片）。"""
    seen: set[str] = set()
    found: list[tuple[str, str, str]] = []
    for attachment_id in ATTACHMENT_PATTERN.findall(content):
        url = f"/attachments/{attachment_id}"
        if url in seen:
            continue
        seen.add(url)
        found.append((url, attachment_id, "attachment"))
    for filename in UPLOAD_PATTERN.findall(content):
        url = f"/uploads/{filename}"
        if url in seen:
            continue
        seen.add(url)
        found.append((url, filename, "upload"))
    return found


async def _read_attachment_image(
    session: AsyncSession,
    owner: str,
    key: str,
    kind: str,
    storage: Storage,
    target: AttachmentStore,
) -> tuple[str, str, bytes] | None:
    if kind == "attachment":
        row = await attachment_service.find(session, owner, key)
        if row is None or not _is_image(row.filename, row.content_type):
            return None
        try:
            data = await attachment_service.read(target, row)
        except ApiError:
            return None
        return row.filename, row.content_type or "application/octet-stream", data
    row = await attachment_service.find_legacy(session, owner, key)
    if row is not None:
        if not _is_image(row.filename, row.content_type):
            return None
        try:
            data = await attachment_service.read(target, row)
        except ApiError:
            return None
        return row.filename, row.content_type or "application/octet-stream", data
    relative = f"uploads/{key}"
    if not storage.exists(relative) or not _is_image(key):
        return None
    data = storage.read(relative)
    media_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    return key, media_type, data


def _rewrite_excalidraw_fences(content: str, mapping: dict[str, str]) -> str:
    if not mapping or "```" not in content:
        return content

    def replace(match: re.Match[str]) -> str:
        source = match.group(2).strip()
        replacement = mapping.get(source)
        if replacement is None:
            return match.group(0)
        return match.group(1) + replacement + match.group(3)

    return EXCALIDRAW_FENCE_RE.sub(replace, content)


async def _inline_images(
    session: AsyncSession,
    owner: str,
    content: str,
    storage: Storage,
    target: AttachmentStore,
) -> str:
    replacements: dict[str, str] = {}
    for url, key, kind in _image_urls_of(content):
        if url not in content:
            continue
        loaded = await _read_attachment_image(session, owner, key, kind, storage, target)
        if loaded is None:
            continue
        _, media_type, data = loaded
        encoded = base64.b64encode(data).decode("ascii")
        replacements[url] = f"data:{media_type};base64,{encoded}"
    for old, new in replacements.items():
        content = content.replace(old, new)
    return content


async def export_zip(
    session: AsyncSession,
    owner: str,
    storage: Storage,
    store: AttachmentStore | None = None,
) -> tuple[str, bytes]:
    target = store or LocalAttachmentStore(storage)
    folders = await notebook_service.list_folders(session, owner)
    children: dict[str | None, list[NotebookFolder]] = defaultdict(list)
    for folder in folders:
        children[folder.parent_id].append(folder)

    folder_paths: dict[str, str] = {}

    def walk(parent_id: str | None, parent_path: str) -> None:
        used: set[str] = set()
        for folder in children.get(parent_id, []):
            name = _unique_name(_safe_name(folder.title, "文件夹"), "", used)
            path = f"{parent_path}/{name}" if parent_path else name
            folder_paths[folder.id] = path
            walk(folder.id, path)

    walk(None, "")

    notes = list(
        await session.scalars(
            select(NotebookNote)
            .where(NotebookNote.owner == owner)
            .order_by(NotebookNote.updated_at.desc(), NotebookNote.name.asc())
        )
    )
    diagrams = list(
        await session.scalars(
            select(NotebookDiagram)
            .where(NotebookDiagram.owner == owner)
            .order_by(NotebookDiagram.updated_at.desc(), NotebookDiagram.name.asc())
        )
    )
    placements: dict[tuple[str, str], str] = {}
    for folder_id, item_kind, item_name in await session.execute(
        select(
            notebook_service.NotebookItem.folder_id,
            notebook_service.NotebookItem.kind,
            notebook_service.NotebookItem.name,
        ).where(notebook_service.NotebookItem.owner == owner)
    ):
        if folder_id in folder_paths:
            placements[(item_kind, item_name)] = folder_id

    # 先为所有条目分配 ZIP 路径，再根据笔记位置生成资源相对链接
    used_by_dir: dict[str, set[str]] = defaultdict(set)
    entries: list[dict] = []
    diagram_stems: dict[str, str] = {}

    for diagram in diagrams:
        folder_id = placements.get(("diagram", diagram.name))
        dir_path = folder_paths.get(folder_id or "", "")
        base = _safe_name(diagram.title, "未命名图")
        filename = _unique_name(base, ".excalidraw", used_by_dir[dir_path])
        entries.append(
            {
                "kind": "diagram",
                "obj": diagram,
                "dir": dir_path,
                "name": filename,
                "stem": filename[: -len(".excalidraw")],
            }
        )
        diagram_stems[diagram.name] = filename[: -len(".excalidraw")]
        if diagram.title:
            diagram_stems.setdefault(diagram.title, filename[: -len(".excalidraw")])

    for note in notes:
        folder_id = placements.get(("note", note.name))
        dir_path = folder_paths.get(folder_id or "", "")
        base = _safe_name(note.title, "未命名笔记")
        filename = _unique_name(base, ".md", used_by_dir[dir_path])
        entries.append(
            {
                "kind": "note",
                "obj": note,
                "dir": dir_path,
                "name": filename,
                "path": f"{dir_path}/{filename}" if dir_path else filename,
            }
        )

    assets: dict[str, bytes] = {}
    asset_names: set[str] = set()
    url_to_asset: dict[str, str] = {}

    async def ensure_asset(url: str, key: str, kind: str) -> str | None:
        if url in url_to_asset:
            return url_to_asset[url]
        loaded = await _read_attachment_image(session, owner, key, kind, storage, target)
        if loaded is None:
            return None
        filename, _, data = loaded
        if len(data) > MAX_ATTACHMENT_BYTES:
            return None
        name = _unique_name(_safe_name(filename, "image"), "", asset_names)
        zip_path = f"{ASSET_DIR}/{name}"
        assets[zip_path] = data
        url_to_asset[url] = zip_path
        return zip_path

    for entry in entries:
        if entry["kind"] != "note":
            continue
        note: NotebookNote = entry["obj"]
        content = note.content or ""
        for url, key, kind in _image_urls_of(content):
            await ensure_asset(url, key, kind)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder_paths.values(), key=lambda p: (p.count("/"), p)):
            archive.writestr(f"{path}/", b"")
        for entry in entries:
            dir_path = entry["dir"]
            zip_path = f"{dir_path}/{entry['name']}" if dir_path else entry["name"]
            if entry["kind"] == "diagram":
                diagram: NotebookDiagram = entry["obj"]
                archive.writestr(zip_path, (diagram.scene or "").encode("utf-8"))
                continue
            note = entry["obj"]
            content = note.content or ""
            for url, asset_path in url_to_asset.items():
                if url not in content:
                    continue
                base_dir = posixpath.dirname(zip_path) or "."
                relative = posixpath.relpath(asset_path, start=base_dir)
                content = content.replace(url, _md_destination(relative))
            content = _rewrite_excalidraw_fences(content, diagram_stems)
            archive.writestr(zip_path, content.encode("utf-8"))
        for path, data in assets.items():
            archive.writestr(path, data)
    return export_filename(), buffer.getvalue()


async def export_item(
    session: AsyncSession,
    owner: str,
    kind: str,
    name: str,
    storage: Storage,
    store: AttachmentStore | None = None,
) -> tuple[str, str, bytes]:
    target = store or LocalAttachmentStore(storage)
    if kind == "note":
        note = await notebook_service.find_notebook_note(session, owner, name)
        if note is None:
            raise ApiError.not_found()
        content = await _inline_images(session, owner, note.content or "", storage, target)
        filename = f"{_safe_name(note.title, '未命名笔记')}.md"
        return filename, "text/markdown; charset=utf-8", content.encode("utf-8")
    if kind == "diagram":
        diagram = await notebook_service.find_notebook_diagram(session, owner, name)
        if diagram is None:
            raise ApiError.not_found()
        filename = f"{_safe_name(diagram.title, '未命名图')}.excalidraw"
        return filename, "application/json; charset=utf-8", (diagram.scene or "").encode("utf-8")
    raise ApiError.bad_request("不支持的导出类型")


def _decode_zip_name(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if not (info.flag_bits & 0x800):
        try:
            name = name.encode("cp437").decode("gbk")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return name


def _normalize_zip_path(raw: str) -> str | None:
    path = raw.replace("\\", "/")
    if path.startswith("/"):
        return None
    parts = [part for part in path.split("/") if part and part != "."]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def _ignored_entry(path: str) -> bool:
    parts = path.split("/")
    return any(part.startswith(".") for part in parts) or parts[0] == "__MACOSX"


def _ignored_folder(path: str) -> bool:
    if _ignored_entry(path):
        return True
    return path.split("/")[0] == ASSET_DIR


async def _folder_map(
    session: AsyncSession,
    owner: str,
    folder_paths: list[str],
    result: NotebookImportResult,
) -> dict[str, str]:
    folders = await notebook_service.list_folders(session, owner)
    path_ids: dict[str, str] = {}
    for folder_path in sorted(folder_paths, key=lambda p: (p.count("/"), p)):
        if _ignored_folder(folder_path):
            continue
        parent_path = folder_path.rsplit("/", 1)[0] if "/" in folder_path else ""
        parent_id = path_ids.get(parent_path)
        if parent_path and parent_id is None:
            continue
        title = _safe_name(folder_path.rsplit("/", 1)[-1], "文件夹")
        existing = next(
            (
                folder
                for folder in folders
                if folder.parent_id == parent_id and folder.title == title
            ),
            None,
        )
        if existing is not None:
            path_ids[folder_path] = existing.id
            continue
        siblings = [f.position for f in folders if f.parent_id == parent_id]
        folder = NotebookFolder(
            id=str(uuid4()),
            owner=owner,
            title=title,
            parent_id=parent_id,
            position=max(siblings) + 1 if siblings else 0,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(folder)
        await session.commit()
        await session.refresh(folder)
        folders.append(folder)
        path_ids[folder_path] = folder.id
        result.folders_created += 1
    return path_ids


async def _save_image(
    session: AsyncSession,
    owner: str,
    store: AttachmentStore,
    filename: str,
    data: bytes,
    result: NotebookImportResult,
) -> str | None:
    if not data or len(data) > MAX_ATTACHMENT_BYTES:
        _warn(result, f"图片过大已跳过：{filename}")
        return None
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if not _is_image(filename, media_type):
        return None
    row = await attachment_service.save(
        session, owner, store, filename, media_type, data, strict=False
    )
    return attachment_service.url_of(row)


async def _replace_data_images(
    content: str,
    session: AsyncSession,
    owner: str,
    store: AttachmentStore,
    result: NotebookImportResult,
    data_cache: dict[str, str],
) -> str:
    if "data:image/" not in content.lower():
        return content
    matches = list(DATA_IMAGE_RE.finditer(content))
    for match in matches:
        raw = match.group(0)
        if raw in data_cache:
            continue
        subtype = match.group(1).lower()
        extension = {"jpeg": "jpg", "jpg": "jpg", "svg+xml": "svg"}.get(subtype, subtype)
        try:
            data = base64.b64decode(match.group(2), validate=False)
        except (binascii.Error, ValueError):
            _warn(result, "正文里有无法解析的 base64 图片，已保留原文")
            continue
        url = await _save_image(
            session,
            owner,
            store,
            f"image-{len(data_cache) + 1}.{extension}",
            data,
            result,
        )
        if url is None:
            continue
        data_cache[raw] = url
        result.images_imported += 1
    if not data_cache:
        return content
    return DATA_IMAGE_RE.sub(lambda m: data_cache.get(m.group(0), m.group(0)), content)


async def _resolve_zip_images(
    content: str,
    md_path: str,
    files: dict[str, bytes],
    session: AsyncSession,
    owner: str,
    store: AttachmentStore,
    result: NotebookImportResult,
    image_cache: dict[str, str],
) -> str:
    targets: set[str] = set()
    for match in MD_IMAGE_RE.finditer(content):
        targets.add(match.group(2))
    for match in HTML_IMG_RE.finditer(content):
        targets.add(match.group(3))
    replacements: dict[str, str] = {}
    for raw in targets:
        target = raw.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if not target or target.startswith("/") or target.startswith("#"):
            continue
        if target.lower().startswith("data:") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        cleaned = unquote(target.split("#", 1)[0].split("?", 1)[0]).replace("\\", "/")
        if not cleaned:
            continue
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(md_path), cleaned))
        if resolved in ("..", ".") or resolved.startswith("../") or resolved.startswith("/"):
            continue
        data = files.get(resolved)
        if data is None:
            _warn(result, f"引用的图片不存在：{resolved}")
            continue
        if resolved in image_cache:
            replacements[raw] = image_cache[resolved]
            continue
        url = await _save_image(
            session, owner, store, posixpath.basename(resolved), data, result
        )
        if url is None:
            continue
        image_cache[resolved] = url
        replacements[raw] = url
        result.images_imported += 1
    if not replacements:
        return content

    def replace_md(match: re.Match[str]) -> str:
        replacement = replacements.get(match.group(2))
        if replacement is None:
            return match.group(0)
        return match.group(1) + replacement + match.group(3)

    def replace_html(match: re.Match[str]) -> str:
        replacement = replacements.get(match.group(3))
        if replacement is None:
            return match.group(0)
        return match.group(1) + match.group(2) + replacement + match.group(2)

    content = MD_IMAGE_RE.sub(replace_md, content)
    return HTML_IMG_RE.sub(replace_html, content)


async def _import_zip(
    session: AsyncSession,
    owner: str,
    data: bytes,
    store: AttachmentStore,
) -> NotebookImportResult:
    result = NotebookImportResult()
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ApiError.bad_request("ZIP 压缩包无法读取") from error
    files: dict[str, bytes] = {}
    explicit_dirs: set[str] = set()
    md_paths: list[str] = []
    diagram_paths: list[str] = []
    other_files: set[str] = set()
    total = 0
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_FILES:
            raise ApiError.bad_request(f"压缩包文件数量不能超过 {MAX_ZIP_FILES}")
        for info in infos:
            raw_name = _decode_zip_name(info)
            path = _normalize_zip_path(raw_name)
            if path is None or _ignored_entry(path):
                continue
            if info.is_dir() or raw_name.endswith("/"):
                explicit_dirs.add(path)
                continue
            if info.file_size > MAX_ATTACHMENT_BYTES:
                _warn(result, f"文件过大已忽略：{path}")
                continue
            total += max(0, info.file_size)
            if total > MAX_ZIP_UNCOMPRESSED:
                raise ApiError.bad_request("压缩包解压后体积过大")
            payload = archive.read(info)
            if len(payload) > MAX_ATTACHMENT_BYTES:
                _warn(result, f"文件过大已忽略：{path}")
                continue
            files[path] = payload
            lower = path.lower()
            if lower.endswith((".md", ".markdown")):
                md_paths.append(path)
            elif lower.endswith((".excalidraw", ".excalidraw.json")):
                diagram_paths.append(path)
            else:
                other_files.add(path)

    source_paths = set(md_paths) | set(diagram_paths)
    candidate_dirs: set[str] = set()
    for path in explicit_dirs:
        current = path
        while current:
            candidate_dirs.add(current)
            current = posixpath.dirname(current)
    for path in source_paths:
        current = posixpath.dirname(path)
        while current:
            candidate_dirs.add(current)
            current = posixpath.dirname(current)

    folder_paths: list[str] = []
    for folder_path in candidate_dirs:
        if _ignored_folder(folder_path):
            continue
        prefix = folder_path + "/"
        has_source = any(path.startswith(prefix) for path in source_paths)
        has_any_file = any(path.startswith(prefix) for path in files)
        if has_source or not has_any_file:
            folder_paths.append(folder_path)
    folder_ids = await _folder_map(session, owner, folder_paths, result)

    diagram_refs: dict[str, str] = {}
    for path in sorted(diagram_paths):
        raw = files[path]
        if len(raw) > MAX_SCENE_CHARS:
            _warn(result, f"图文件过大已跳过：{path}")
            continue
        try:
            scene = raw.decode("utf-8-sig")
            parsed = json.loads(scene)
        except (UnicodeDecodeError, ValueError):
            _warn(result, f"不是有效的 .excalidraw 文件：{path}")
            continue
        if not isinstance(parsed, dict) or not isinstance(parsed.get("elements"), list):
            _warn(result, f"不是有效的 .excalidraw 文件：{path}")
            continue
        title = _stem(path, "未命名图", 200)
        diagram = await notebook_service.create_notebook_diagram(
            session, owner, title=title, scene=scene
        )
        result.diagrams_imported += 1
        diagram_refs[title] = diagram.name
        diagram_refs[_stem(path, "未命名图", 200)] = diagram.name
        folder_id = folder_ids.get(posixpath.dirname(path))
        if folder_id:
            await notebook_service.move_item(
                session, owner, "diagram", diagram.name, folder_id
            )

    image_cache: dict[str, str] = {}
    data_cache: dict[str, str] = {}
    for path in sorted(md_paths):
        raw = files[path]
        content = raw.decode("utf-8-sig", errors="replace")
        content = await _replace_data_images(
            content, session, owner, store, result, data_cache
        )
        content = await _resolve_zip_images(
            content, path, files, session, owner, store, result, image_cache
        )
        content = _rewrite_excalidraw_fences(content, diagram_refs)
        if len(content) > MAX_NOTE_CHARS:
            _warn(result, f"正文超过 {MAX_NOTE_CHARS} 字已跳过：{path}")
            continue
        title = _stem(path, "未命名笔记", 200)
        note = await notebook_service.create_notebook_note(
            session, owner, title=title, content=content
        )
        result.notes_imported += 1
        folder_id = folder_ids.get(posixpath.dirname(path))
        if folder_id:
            await notebook_service.move_item(
                session, owner, "note", note.name, folder_id
            )
    result.ignored_files = len(other_files - set(image_cache))
    return result


async def import_file(
    session: AsyncSession,
    owner: str,
    filename: str,
    data: bytes,
    folder_id: str | None = None,
    storage: Storage | None = None,
    store: AttachmentStore | None = None,
) -> NotebookImportResult:
    if not data:
        raise ApiError.bad_request("文件内容为空")
    if len(data) > MAX_IMPORT_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "导入文件不能超过 100MB")
    target_store = store or (LocalAttachmentStore(storage) if storage is not None else None)
    if target_store is None:
        raise ApiError.bad_request("附件存储不可用")
    normalized = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    lower = normalized.lower()
    target_folder = None
    if folder_id:
        try:
            target_folder = await notebook_service.get_folder(session, owner, folder_id)
        except ApiError as error:
            raise ApiError.bad_request("目标文件夹不存在") from error

    if lower.endswith(".zip"):
        return await _import_zip(session, owner, data, target_store)

    result = NotebookImportResult()
    title_fallback = "未命名笔记" if lower.endswith((".md", ".markdown")) else "未命名图"
    title = _stem(normalized, title_fallback, 200)
    if lower.endswith((".md", ".markdown")):
        content = data.decode("utf-8-sig", errors="replace")
        content = await _replace_data_images(
            content, session, owner, target_store, result, {}
        )
        if len(content) > MAX_NOTE_CHARS:
            raise ApiError.bad_request(f"Markdown 正文不能超过 {MAX_NOTE_CHARS} 字")
        note = await notebook_service.create_notebook_note(
            session, owner, title=title, content=content
        )
        result.notes_imported = 1
        if target_folder is not None:
            await notebook_service.move_item(
                session, owner, "note", note.name, target_folder.id
            )
        return result
    if lower.endswith((".excalidraw", ".excalidraw.json")):
        if len(data) > MAX_SCENE_CHARS:
            raise ApiError.bad_request("图文件过大")
        try:
            scene = data.decode("utf-8-sig")
            parsed = json.loads(scene)
        except (UnicodeDecodeError, ValueError) as error:
            raise ApiError.bad_request("不是有效的 .excalidraw 文件") from error
        if not isinstance(parsed, dict) or not isinstance(parsed.get("elements"), list):
            raise ApiError.bad_request("不是有效的 .excalidraw 文件")
        diagram = await notebook_service.create_notebook_diagram(
            session, owner, title=title, scene=scene
        )
        result.diagrams_imported = 1
        if target_folder is not None:
            await notebook_service.move_item(
                session, owner, "diagram", diagram.name, target_folder.id
            )
        return result
    raise ApiError.bad_request("只支持导入 .md、.excalidraw 或 .zip 文件")


# 备份附带本地文件夹：服务端项目的 localPath 目录与浏览器上传的笔记关联目录
SKIP_LOCAL_DIRS = {
    ".git",
    ".obsidian",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
}
MAX_LOCAL_FILES = 400
MAX_LOCAL_SCAN_FILES = 5000
MAX_LOCAL_TOTAL_BYTES = 80 * 1024 * 1024


def _md_relative_image_paths(md_path: str, content: str) -> set[str]:
    raw_targets: set[str] = set()
    for match in MD_IMAGE_RE.finditer(content):
        raw_targets.add(match.group(2))
    for match in HTML_IMG_RE.finditer(content):
        raw_targets.add(match.group(3))
    paths: set[str] = set()
    for raw in raw_targets:
        target = raw.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if not target or target.startswith(("/", "#")):
            continue
        if target.lower().startswith("data:") or re.match(
            r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target
        ):
            continue
        cleaned = unquote(target.split("#", 1)[0].split("?", 1)[0]).replace("\\", "/")
        if not cleaned:
            continue
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(md_path), cleaned))
        if resolved in ("..", ".") or resolved.startswith("../") or resolved.startswith("/"):
            continue
        paths.add(resolved)
    return paths


def pack_local_folder(
    root_name: str, subfolder: str | None, files: dict[str, bytes]
) -> bytes | None:
    """把本地文件夹整理成笔记导入包：只留 Markdown / Excalidraw 与引用图片。"""
    if not files:
        return None
    root = _safe_name(root_name, "本地文件夹")
    prefix = root + (f"/{_safe_name(subfolder, '文件夹')}" if subfolder else "")
    md_files: dict[str, bytes] = {}
    diagram_files: dict[str, bytes] = {}
    for raw_path, data in files.items():
        path = _normalize_zip_path(raw_path)
        if path is None or _ignored_entry(path) or not data:
            continue
        lower = path.lower()
        if lower.endswith((".md", ".markdown")):
            md_files[path] = data
        elif lower.endswith(".excalidraw"):
            diagram_files[path] = data
    if not md_files and not diagram_files:
        return None
    referenced: set[str] = set()
    for path, data in md_files.items():
        referenced |= _md_relative_image_paths(
            path, data.decode("utf-8-sig", errors="replace")
        )
    image_files: dict[str, bytes] = {}
    for image_path in referenced:
        data = files.get(image_path)
        if data is None:
            continue
        normalized = _normalize_zip_path(image_path)
        if normalized is None or _ignored_entry(normalized):
            continue
        if not _is_image(normalized) or len(data) > MAX_ATTACHMENT_BYTES:
            continue
        image_files[normalized] = data
    entries = {**md_files, **diagram_files, **image_files}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in sorted(entries.items()):
            archive.writestr(f"{prefix}/{path}", data)
    return buffer.getvalue()


def pack_uploaded_local_folder(
    root_name: str, items: list[tuple[str, bytes]]
) -> bytes | None:
    files: dict[str, bytes] = {}
    for raw_name, data in items:
        path = _normalize_zip_path(raw_name)
        if path is None or _ignored_entry(path) or not data:
            continue
        if len(data) > MAX_ATTACHMENT_BYTES:
            continue
        files[path] = data
    return pack_local_folder(root_name, None, files)


def collect_directory_files(root: Path) -> tuple[dict[str, bytes], int]:
    """读取本机目录里可进笔记的 Markdown / Excalidraw 与引用图片，返回 (文件表, 跳过数)。"""
    if not root.is_dir():
        return {}, 1
    files: dict[str, bytes] = {}
    skipped = 0
    visited = 0
    total_bytes = 0
    root_resolved = root.resolve()
    image_candidates: dict[str, int] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and name not in SKIP_LOCAL_DIRS
        )
        for filename in sorted(filenames):
            if filename.startswith("."):
                continue
            visited += 1
            if visited > MAX_LOCAL_SCAN_FILES:
                skipped += 1
                continue
            full = Path(dirpath) / filename
            try:
                if full.is_symlink() or not full.is_file():
                    continue
                stat = full.stat()
                if not full.resolve().is_relative_to(root_resolved):
                    continue
                relative = full.relative_to(root).as_posix()
            except (OSError, ValueError):
                skipped += 1
                continue
            lower = filename.lower()
            is_md = lower.endswith((".md", ".markdown"))
            is_diagram = lower.endswith(".excalidraw")
            is_image = _is_image(filename)
            if not (is_md or is_diagram or is_image):
                continue
            if stat.st_size > MAX_ATTACHMENT_BYTES:
                skipped += 1
                continue
            if is_image:
                if len(image_candidates) < MAX_LOCAL_FILES * 4:
                    image_candidates[relative] = stat.st_size
                continue
            if (
                len(files) >= MAX_LOCAL_FILES
                or total_bytes + stat.st_size > MAX_LOCAL_TOTAL_BYTES
            ):
                skipped += 1
                continue
            try:
                data = full.read_bytes()
            except OSError:
                skipped += 1
                continue
            files[relative] = data
            total_bytes += len(data)

    referenced: set[str] = set()
    for path, data in files.items():
        if path.lower().endswith((".md", ".markdown")):
            referenced |= _md_relative_image_paths(
                path, data.decode("utf-8-sig", errors="replace")
            )
    for image_path in sorted(referenced):
        if image_path in files:
            continue
        size = image_candidates.get(image_path)
        if size is None:
            continue
        if (
            len(files) >= MAX_LOCAL_FILES
            or total_bytes + size > MAX_LOCAL_TOTAL_BYTES
        ):
            skipped += 1
            continue
        try:
            data = (root / image_path).read_bytes()
        except OSError:
            skipped += 1
            continue
        files[image_path] = data
        total_bytes += len(data)
    return files, skipped
