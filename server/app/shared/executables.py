"""外部命令查找工具。

服务由计划任务 / 无控制台方式启动时，进程 PATH 可能缺少 Git、Node 等安装目录；
除当前 PATH 外，Windows 下再尝试注册表里的系统 / 用户 PATH 和常见安装位置。
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path


def _split_path(value: str) -> list[str]:
    entries: list[str] = []
    for raw in value.split(os.pathsep):
        entry = os.path.expandvars(raw.strip().strip('"'))
        if entry:
            entries.append(entry)
    return entries


def _windows_registry_paths() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except ImportError:
        return []
    entries: list[str] = []
    locations = (
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    )
    for hive, subkey in locations:
        try:
            with winreg.OpenKey(hive, subkey) as handle:
                value, _ = winreg.QueryValueEx(handle, "Path")
        except OSError:
            continue
        if isinstance(value, str):
            entries.extend(_split_path(value))
    return entries


def _windows_candidates(name: str) -> list[Path]:
    if sys.platform != "win32":
        return []
    filename = f"{name}.exe"
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    program_files_x86 = Path(
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    )
    local_app_data = os.environ.get("LocalAppData")
    roots: list[Path] = []
    if name == "git":
        roots = [program_files / "Git", program_files_x86 / "Git"]
        if local_app_data:
            roots.append(Path(local_app_data) / "Programs" / "Git")
        try:
            import winreg

            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for subkey in (
                    r"SOFTWARE\GitForWindows",
                    r"SOFTWARE\WOW6432Node\GitForWindows",
                ):
                    try:
                        with winreg.OpenKey(hive, subkey) as handle:
                            install, _ = winreg.QueryValueEx(handle, "InstallPath")
                    except OSError:
                        continue
                    if isinstance(install, str) and install.strip():
                        roots.append(Path(os.path.expandvars(install.strip())))
        except ImportError:
            pass
        candidates: list[Path] = []
        for root in roots:
            candidates.extend(
                [
                    root / "cmd" / filename,
                    root / "bin" / filename,
                    root / "mingw64" / "bin" / filename,
                ]
            )
        return candidates
    if name == "node":
        roots = [program_files / "nodejs", program_files_x86 / "nodejs"]
        if local_app_data:
            roots.append(Path(local_app_data) / "Programs" / "nodejs")
        nvm_symlink = os.environ.get("NVM_SYMLINK", "").strip()
        if nvm_symlink:
            roots.append(Path(os.path.expandvars(nvm_symlink)))
        return [root / filename for root in roots]
    return []


def find_executable(
    name: str,
    configured: str = "",
    *,
    extra_paths: Iterable[str] = (),
    candidates: Iterable[str | Path] = (),
) -> str | None:
    """按配置值 / 当前 PATH / 注册表 PATH / 常见安装目录的顺序查找可执行文件。"""
    preferred = os.path.expandvars((configured or "").strip() or name)
    has_separator = os.sep in preferred or "/" in preferred or "\\" in preferred
    if os.path.isabs(preferred) or has_separator:
        path = Path(preferred).expanduser()
        if path.is_file():
            return str(path)
    else:
        found = shutil.which(preferred)
        if found:
            return found

    entries = [
        *_split_path(os.environ.get("PATH", "")),
        *(os.path.expandvars(str(item)) for item in extra_paths),
        *_windows_registry_paths(),
    ]
    lookup_name = Path(preferred).name
    if entries:
        found = shutil.which(lookup_name, path=os.pathsep.join(entries))
        if found:
            return found

    for item in [*candidates, *_windows_candidates(name)]:
        path = Path(item)
        if path.is_file():
            return str(path)
    return None
