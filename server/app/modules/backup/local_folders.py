"""项目本地文件夹在备份中的完整打包与还原。"""

import io
import os
import re
import zipfile
from pathlib import Path, PurePosixPath

SKIP_LOCAL_DIRS = {
    ".git",
    ".hg",
    ".svn",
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
MAX_PROJECT_FILES = 5000
MAX_PROJECT_SCAN_FILES = 20000
MAX_PROJECT_FILE_BYTES = 64 * 1024 * 1024
MAX_PROJECT_TOTAL_BYTES = 400 * 1024 * 1024


def safe_dir_name(raw: str, fallback: str) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw.strip()).strip(". ")
    return text[:80] or fallback


def _relative_path(raw: str) -> str | None:
    text = raw.replace("\\", "/").strip("/")
    if not text or re.match(r"^[A-Za-z]:", text):
        return None
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def collect_project_files(root: Path) -> tuple[dict[str, bytes], int]:
    """读取项目目录里的所有普通文件；只跳过版本库、依赖与构建产物目录。"""
    if not root.is_dir():
        return {}, 1
    files: dict[str, bytes] = {}
    skipped = 0
    visited = 0
    total_bytes = 0
    root_resolved = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name for name in dirnames if name not in SKIP_LOCAL_DIRS
        )
        for filename in sorted(filenames):
            visited += 1
            if visited > MAX_PROJECT_SCAN_FILES:
                skipped += 1
                continue
            full = Path(dirpath) / filename
            try:
                if full.is_symlink() or not full.is_file():
                    continue
                if not full.resolve().is_relative_to(root_resolved):
                    continue
                relative = full.relative_to(root).as_posix()
                size = full.stat().st_size
            except (OSError, ValueError):
                skipped += 1
                continue
            if size > MAX_PROJECT_FILE_BYTES:
                skipped += 1
                continue
            if (
                len(files) >= MAX_PROJECT_FILES
                or total_bytes + size > MAX_PROJECT_TOTAL_BYTES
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
    return files, skipped


def pack_project_folder(files: dict[str, bytes]) -> bytes | None:
    if not files:
        return None
    buffer = io.BytesIO()
    written = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in sorted(files.items()):
            relative = _relative_path(path)
            if relative is None:
                continue
            archive.writestr(relative, data)
            written += 1
    return buffer.getvalue() if written else None


def extract_project_folder(payload: bytes, target: Path) -> bool:
    """把备份里的项目目录解压到 target，拒绝路径穿越，返回是否写入文件。"""
    target_dir = target.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile:
        return False
    count = 0
    total_bytes = 0
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            relative = _relative_path(info.filename)
            if relative is None:
                continue
            if info.file_size > MAX_PROJECT_FILE_BYTES:
                continue
            if (
                count >= MAX_PROJECT_FILES
                or total_bytes + info.file_size > MAX_PROJECT_TOTAL_BYTES
            ):
                continue
            destination = (target_dir / PurePosixPath(relative)).resolve()
            if target_dir != destination and target_dir not in destination.parents:
                continue
            try:
                data = archive.read(info)
            except (OSError, zipfile.BadZipFile, RuntimeError):
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            count += 1
            total_bytes += len(data)
    return count > 0
