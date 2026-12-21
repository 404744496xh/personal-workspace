"""项目 Git 历史：按仓库存，一个仓库一行，提交列表整体覆盖保存。

旧数据没有 repo 字段（存空串）；项目第一次配置仓库时会由项目服务归到第一个仓库。
"""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.projects.models import Project, ProjectGitHistory
from app.modules.projects.schemas import GitCommit, GitHistoryRequest

LEGACY_REPO = ""


async def _require_project(session: AsyncSession, owner: str, project: str) -> Project:
    row = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project)
    )
    if row is None:
        raise ApiError.not_found()
    return row


def _repo_meta(project: Project, repo_id: str) -> dict | None:
    for item in project.repos or []:
        if isinstance(item, dict) and str(item.get("id")) == repo_id:
            return item
    return None


def resolve_repo(project: Project, repo: str | None) -> str:
    """校验并返回仓库 id；项目还没有仓库时沿用旧的空仓库。"""
    repos = [item for item in (project.repos or []) if isinstance(item, dict)]
    if not repos:
        return LEGACY_REPO
    repo_id = (repo or "").strip()
    if not repo_id:
        raise ApiError.bad_request("请指定仓库")
    if _repo_meta(project, repo_id) is None:
        raise ApiError.bad_request("仓库不存在")
    return repo_id


def _authored_at(commit: dict) -> datetime:
    value = str(commit.get("authoredAt") or "").replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.min


def normalize_commits(commits: list[GitCommit]) -> list[dict]:
    """按 hash 去重，按作者时间倒序；存 camelCase，和插件/前端保持一致。"""
    unique: dict[str, dict] = {}
    for commit in commits:
        data = commit.model_dump(by_alias=True)
        data.pop("repo", None)
        unique[data["hash"]] = data
    return sorted(unique.values(), key=_authored_at, reverse=True)


def _summary(commit: dict) -> dict:
    # 列表不返回正文和文件变更，点开某条时再取详情
    item = dict(commit)
    item.pop("body", None)
    item.pop("files", None)
    return item


def _rows_by_repo(
    rows: list[ProjectGitHistory],
) -> dict[str, ProjectGitHistory]:
    result: dict[str, ProjectGitHistory] = {}
    for row in rows:
        # 旧数据可能有多条同一项目记录，保留最近导入的那条
        current = result.get(row.repo)
        if current is None or (row.imported_at or datetime.min) > (
            current.imported_at or datetime.min
        ):
            result[row.repo] = row
    return result


def history_view(project: Project, rows: list[ProjectGitHistory]) -> dict:
    by_repo = _rows_by_repo(rows)
    commits: list[dict] = []
    for repo_id, row in by_repo.items():
        for commit in row.commits or []:
            item = _summary(commit)
            item["repo"] = repo_id
            commits.append(item)
    commits.sort(key=_authored_at, reverse=True)

    repo_views: list[dict] = []
    for item in project.repos or []:
        if not isinstance(item, dict):
            continue
        repo_id = str(item.get("id") or "")
        row = by_repo.get(repo_id)
        repo_views.append(
            {
                "id": repo_id,
                "name": item.get("name") or repo_id,
                "platform": item.get("platform"),
                "url": item.get("url"),
                "branch": item.get("branch"),
                "localPath": item.get("localPath"),
                "importedAt": isoformat(row.imported_at) if row is not None else None,
                "commitCount": len(row.commits or []) if row is not None else 0,
                "branches": list(row.branches or []) if row is not None else [],
            }
        )
    if LEGACY_REPO in by_repo:
        row = by_repo[LEGACY_REPO]
        repo_views.insert(
            0,
            {
                "id": LEGACY_REPO,
                "name": "未关联仓库",
                "platform": None,
                "url": None,
                "branch": None,
                "localPath": None,
                "importedAt": isoformat(row.imported_at),
                "commitCount": len(row.commits or []),
                "branches": list(row.branches or []),
            },
        )

    imported = [
        row.imported_at for row in by_repo.values() if row.imported_at is not None
    ]
    return {
        "project": project.name,
        "importedAt": isoformat(max(imported)) if imported else None,
        "commits": commits,
        "repos": repo_views,
    }


async def _rows(
    session: AsyncSession, owner: str, project: str
) -> list[ProjectGitHistory]:
    result = await session.scalars(
        select(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner, ProjectGitHistory.project == project
        )
    )
    return list(result)


async def get_commit(
    session: AsyncSession,
    owner: str,
    project: str,
    commit_hash: str,
    repo: str | None = None,
) -> dict:
    project_row = await _require_project(session, owner, project)
    repo_id = (repo or "").strip() if repo is not None else None
    if repo_id is not None and repo_id:
        resolve_repo(project_row, repo_id)
    needle = commit_hash.strip().lower()
    for row in await _rows(session, owner, project):
        if repo_id and row.repo != repo_id:
            continue
        for commit in row.commits or []:
            if str(commit.get("hash") or "").lower() == needle:
                return commit
    raise ApiError.not_found()


async def get_history(
    session: AsyncSession, owner: str, project: str, repo: str | None = None
) -> dict:
    project_row = await _require_project(session, owner, project)
    rows = await _rows(session, owner, project)
    # 指定仓库时只返回该仓库的提交和元信息
    if repo:
        repo_id = resolve_repo(project_row, repo)
        rows = [row for row in rows if row.repo == repo_id]
        view = history_view(project_row, rows)
        view["repos"] = [
            item for item in view["repos"] if str(item.get("id")) == repo_id
        ]
        return view
    return history_view(project_row, rows)


async def save_history(
    session: AsyncSession,
    owner: str,
    project: str,
    repo: str | None,
    payload: GitHistoryRequest,
    branches: list[dict] | None = None,
) -> dict:
    project_row = await _require_project(session, owner, project)
    repo_id = resolve_repo(project_row, repo)
    commits = normalize_commits(payload.commits)
    row = await session.scalar(
        select(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner,
            ProjectGitHistory.project == project,
            ProjectGitHistory.repo == repo_id,
        )
    )
    if row is None:
        row = ProjectGitHistory(
            name=str(uuid4()),
            owner=owner,
            project=project,
            repo=repo_id,
            commits=commits,
            branches=branches or [],
        )
        session.add(row)
    else:
        row.commits = commits
        if branches is not None:
            # 手动粘贴导入不带分支信息，保留上次同步的结果
            row.branches = branches
        row.imported_at = utcnow()
        row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return history_view(project_row, await _rows(session, owner, project))


async def delete_history(
    session: AsyncSession, owner: str, project: str, repo: str | None = None
) -> None:
    project_row = await _require_project(session, owner, project)
    if repo:
        repo_id = resolve_repo(project_row, repo)
        await session.execute(
            delete(ProjectGitHistory).where(
                ProjectGitHistory.owner == owner,
                ProjectGitHistory.project == project,
                ProjectGitHistory.repo == repo_id,
            )
        )
    else:
        # 未指定仓库时清空整个项目的 Git 历史，兼容旧调用
        await session.execute(
            delete(ProjectGitHistory).where(
                ProjectGitHistory.owner == owner, ProjectGitHistory.project == project
            )
        )
    await session.commit()


async def delete_for_project(session: AsyncSession, owner: str, project: str) -> None:
    """项目删除时一并清理，由调用方统一 commit。"""
    await session.execute(
        delete(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner, ProjectGitHistory.project == project
        )
    )
