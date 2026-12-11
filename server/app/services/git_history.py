"""项目 Git 历史：一个项目一份，手动导入的提交列表整体覆盖保存。"""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.db import isoformat, utcnow
from app.models.git_history import ProjectGitHistory
from app.models.project import Project
from app.schemas.git_history import GitCommit, GitHistoryRequest


async def _require_project(session: AsyncSession, owner: str, project: str) -> None:
    exists = await session.scalar(
        select(Project.name).where(Project.owner == owner, Project.name == project)
    )
    if not exists:
        raise ApiError.not_found()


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
        unique[data["hash"]] = data
    return sorted(unique.values(), key=_authored_at, reverse=True)


def history_view(project: str, row: ProjectGitHistory | None) -> dict:
    return {
        "project": project,
        "imported_at": isoformat(row.imported_at) if row is not None else None,
        "commits": list(row.commits or []) if row is not None else [],
    }


async def get_history(session: AsyncSession, owner: str, project: str) -> dict:
    await _require_project(session, owner, project)
    row = await session.scalar(
        select(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner, ProjectGitHistory.project == project
        )
    )
    return history_view(project, row)


async def save_history(
    session: AsyncSession, owner: str, project: str, payload: GitHistoryRequest
) -> dict:
    await _require_project(session, owner, project)
    commits = normalize_commits(payload.commits)
    row = await session.scalar(
        select(ProjectGitHistory).where(
            ProjectGitHistory.owner == owner, ProjectGitHistory.project == project
        )
    )
    if row is None:
        row = ProjectGitHistory(
            name=str(uuid4()), owner=owner, project=project, commits=commits
        )
        session.add(row)
    else:
        row.commits = commits
        row.imported_at = utcnow()
        row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return history_view(project, row)


async def delete_history(session: AsyncSession, owner: str, project: str) -> None:
    await _require_project(session, owner, project)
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
