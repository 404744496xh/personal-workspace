"""本机 Git 同步：在独立服务所在机器上读取本地仓库的提交历史、分支与文件变更。

只有独立服务部署在本机时才有意义；线上插件（跑在服务器上）继续用手动粘贴导入。
命令通过 subprocess 以参数列表执行，不经过 shell；路径来自项目属性。
"""

import re
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.projects import git_history
from app.modules.projects.models import Project
from app.modules.projects.schemas import GitBranch, GitCommit, GitFile, GitHistoryRequest
from app.shared.executables import find_executable

# 与前端解析的格式一致：记录用 \x1e 分隔，字段用 \x1f 分隔；name-status 跟在正文后面
PRETTY = "%x1e%H%x1f%P%x1f%an%x1f%aI%x1f%D%x1f%s%x1f%b"
BRANCH_FORMAT = (
    "%(refname)%09%(refname:short)%09%(objectname)%09%(HEAD)%09%(upstream:track)"
)
MAX_COMMITS = 5000
MAX_FILES = 200
MAX_BRANCHES = 500
TIMEOUT_SECONDS = 30

FILE_LINE = re.compile(r"^([AMDRCT])\d*\t(.*)$")
AHEAD = re.compile(r"ahead (\d+)")
BEHIND = re.compile(r"behind (\d+)")


def _resolve_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ApiError.bad_request("本地文件夹必须是绝对路径")
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise ApiError.bad_request("本地文件夹不存在") from error
    if not resolved.is_dir():
        raise ApiError.bad_request("本地文件夹不是目录")
    if not (resolved / ".git").exists():
        raise ApiError.bad_request("该文件夹不是 git 仓库")
    return resolved


def _file_of(line: str) -> GitFile | None:
    matched = FILE_LINE.match(line)
    if not matched:
        return None
    status = matched.group(1)
    paths = matched.group(2).split("\t")
    old_path = None
    if status in {"R", "C"} and len(paths) >= 2:
        old_path = paths[0][:500]
        path = paths[1]
    else:
        path = paths[0]
    path = path.strip()[:500]
    if not path:
        return None
    return GitFile(path=path, status=status, old_path=old_path)


def _parse(output: str) -> list[GitCommit]:
    commits: list[GitCommit] = []
    for record in output.split("\x1e"):
        lines = record.splitlines()
        if not lines:
            continue
        parts = lines[0].split("\x1f")
        if len(parts) < 6:
            continue
        commit_hash = parts[0].strip()
        parents = [item for item in parts[1].split() if item]
        author = parts[2].strip()
        authored_at = parts[3].strip()
        refs = [item.strip() for item in parts[4].split(",") if item.strip()]
        subject = parts[5]
        body_parts = [parts[6]] if len(parts) > 6 else []
        files: list[GitFile] = []
        for line in lines[1:]:
            parsed = _file_of(line)
            if parsed is not None:
                if len(files) < MAX_FILES:
                    files.append(parsed)
                continue
            body_parts.append(line)
        try:
            commits.append(
                GitCommit(
                    hash=commit_hash,
                    parents=parents,
                    author=author,
                    authored_at=authored_at,
                    subject=subject,
                    body="\n".join(body_parts).strip("\r\n"),
                    refs=refs,
                    files=files,
                )
            )
        except ValueError:
            # 单条解析失败不影响整次同步
            continue
    return commits


def _parse_branches(output: str) -> list[GitBranch]:
    branches: list[GitBranch] = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        full, name, tip, head, track = parts[:5]
        # 跳过远程仓库的符号引用（refs/remotes/origin/HEAD），它会显示成 "origin"
        if full.endswith("/HEAD"):
            continue
        ahead = int(AHEAD.search(track).group(1)) if AHEAD.search(track) else 0
        behind = int(BEHIND.search(track).group(1)) if BEHIND.search(track) else 0
        branches.append(
            GitBranch(
                name=name.strip(),
                remote=full.startswith("refs/remotes/"),
                current=head.strip() == "*",
                tip=tip.strip(),
                ahead=ahead,
                behind=behind,
            )
        )
        if len(branches) >= MAX_BRANCHES:
            break
    return branches


async def sync_repo(
    session: AsyncSession, owner: str, project_name: str, repo_id: str
) -> dict:
    settings = get_settings()
    if not settings.local_git_enabled:
        raise ApiError(403, "LOCAL_GIT_DISABLED", "本机 Git 同步已关闭")

    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project_name)
    )
    if project is None:
        raise ApiError.not_found()
    resolved_repo = git_history.resolve_repo(project, repo_id)
    meta = next(
        (
            item
            for item in project.repos or []
            if isinstance(item, dict) and str(item.get("id")) == resolved_repo
        ),
        None,
    )
    if meta is None:
        raise ApiError.bad_request("仓库不存在")
    raw_path = str(meta.get("localPath") or "").strip()
    if not raw_path:
        raise ApiError.bad_request("该仓库还没有配置本地文件夹")

    path = _resolve_path(raw_path)
    git = find_executable("git", settings.git_binary)
    if not git:
        raise ApiError(
            500,
            "GIT_NOT_FOUND",
            "本机没有找到 git 命令，请安装 Git 或设置 GIT_BINARY / GIT_EXECUTABLE",
        )
    log_command = [
        git,
        "-C",
        str(path),
        "log",
        "--all",
        "--date=iso-strict",
        "--name-status",
        f"--max-count={MAX_COMMITS}",
        f"--pretty=format:{PRETTY}",
    ]
    branch_command = [
        git,
        "-C",
        str(path),
        "for-each-ref",
        f"--format={BRANCH_FORMAT}",
        "refs/heads",
        "refs/remotes",
    ]
    try:
        logged = await _run(log_command)
        branched = await _run(branch_command)
    except FileNotFoundError as error:
        raise ApiError(
            500,
            "GIT_NOT_FOUND",
            "本机没有找到 git 命令，请安装 Git 或设置 GIT_BINARY / GIT_EXECUTABLE",
        ) from error
    except subprocess.TimeoutExpired as error:
        raise ApiError(504, "GIT_TIMEOUT", "读取 git 历史超时") from error

    if logged.returncode != 0:
        message = (logged.stderr or "").strip()[:300]
        raise ApiError.bad_request(f"读取 git 历史失败：{message or '未知错误'}")

    commits = _parse(logged.stdout or "")
    branches = (
        _parse_branches(branched.stdout or "") if branched.returncode == 0 else []
    )
    saved = await git_history.save_history(
        session,
        owner,
        project_name,
        resolved_repo,
        GitHistoryRequest(commits=commits),
        branches=[branch.model_dump() for branch in branches],
    )
    return {
        "repo": resolved_repo,
        "name": str(meta.get("name") or resolved_repo),
        "commitCount": len(commits),
        "importedAt": saved.get("importedAt"),
    }


async def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """放到线程里执行，避免 Windows 事件循环不支持子进程的问题。"""
    import asyncio

    def call() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )

    return await asyncio.to_thread(call)
