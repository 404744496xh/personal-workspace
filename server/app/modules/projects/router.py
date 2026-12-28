from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, require_confirm
from app.core.errors import ApiError
from app.modules.projects import agents as agents_service
from app.modules.projects import git_history as git_service
from app.modules.projects import service
from app.modules.projects.schemas import (
    GitCommit,
    GitHistoryRequest,
    GitHistoryView,
    GitSyncRequest,
    GitSyncResult,
    LocalSyncRequest,
    LocalSyncResult,
    ModuleRenameRequest,
    ProjectAgentsRequest,
    ProjectAgentsView,
    ProjectUpsertRequest,
    ProjectView,
)
from app.modules.projects.views import project_view

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectView], summary="查询项目列表")
async def list_projects(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectView]:
    """返回当前用户的全部项目，按创建时间升序。每项包含模块标签、状态与阶段历史、环境配置（URL / 变量 / 默认鉴权 / 自动登录）、仓库列表、项目标签（报告只收录带「工作」标签的项目）与 `swaggerUrl`。"""
    return [project_view(item) for item in await service.list_projects(session, owner)]


@router.post("", response_model=ProjectView, summary="创建项目")
async def create_project(
    payload: ProjectUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    """`title` 必填且最长 200。`modules` 最多 20 个、单个最长 32；`tags` 最多 10 个。`environments` 最多 10 个，名称不可重复，URL 留空或以 http(s):// 开头，每个环境最多 50 个变量且 key 唯一；`autoLogin` 仅在 `auth.type=bearer` 时可用且必须填写 `loginUrl`。不传 `environments` 时自动补充开发 / 测试 / 生产三个空环境。"""
    return project_view(await service.create_project(session, owner, payload))


@router.put("/{name}", response_model=ProjectView, summary="更新项目")
async def update_project(
    name: str,
    payload: ProjectUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    """整体更新项目（PUT），字段规则同创建。`status` 取值 `NOT_STARTED/DEV/TEST/RELEASED/MAINTENANCE/ARCHIVED`（`ACCEPTED` 兼容为 `ARCHIVED`）；传 `statusHistory` 时最后一项状态必须与 `status` 一致，日期按顺序且相邻不重复。"""
    return project_view(await service.update_project(session, owner, name, payload))


@router.put("/{name}/modules/rename", response_model=ProjectView, summary="重命名项目模块")
async def rename_module(
    name: str,
    payload: ModuleRenameRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    """请求体 `{from, to}`（对外 JSON 字段名为 `from`），把项目上的模块标签改名，并同步迁移当前用户待办 / 文档 / 图上的同名模块引用。"""
    return project_view(
        await service.rename_module(session, owner, name, payload.from_module, payload.to)
    )


@router.delete("/{name}", status_code=204, summary="删除项目")
async def delete_project(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """删除指定项目；存在未删除待办时返回 409。需要 `?confirm=true`。"""
    await service.delete_project(session, owner, name)
    return Response(status_code=204)


@router.get("/{name}/agents", response_model=ProjectAgentsView, summary="读取项目 AGENTS.md")
async def get_agents(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectAgentsView:
    """返回项目关联的 AGENTS.md 内容与更新时间；从未保存时 `content` 为空字符串。"""
    return ProjectAgentsView(
        **await agents_service.get_agents(session, owner, name)
    )


@router.put("/{name}/agents", response_model=ProjectAgentsView, summary="保存项目 AGENTS.md")
async def save_agents(
    name: str,
    payload: ProjectAgentsRequest,
    request: Request,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectAgentsView:
    # 和插件一致：原始请求体不超过 256KiB
    """覆盖保存项目 AGENTS.md，`content` 最长 200000 字符；请求体超过 256KiB 返回 413。"""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > 256 * 1024:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    return ProjectAgentsView(
        **await agents_service.save_agents(session, owner, name, payload.content)
    )


@router.get("/{name}/git", response_model=GitHistoryView, summary="读取项目 Git 历史")
async def get_git_history(
    name: str,
    repo: str | None = Query(default=None, description="项目仓库 id；不传时使用项目下第一个仓库"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitHistoryView:
    """可用 `repo`（仓库 id）筛选指定仓库；返回 `{project, importedAt, commits, repos}`，`commits` 为已导入提交并按作者时间倒序，`repos` 给出各仓库的提交数、分支摘要与同步时间。"""
    return GitHistoryView(
        **await git_service.get_history(session, owner, name, repo)
    )


@router.get("/{name}/git/{hash}", response_model=GitCommit, summary="查看单条 Git 提交")
async def get_git_commit(
    name: str,
    hash: str,
    repo: str | None = Query(default=None, description="项目仓库 id；不传时使用项目下第一个仓库"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitCommit:
    """按 `hash` 读取单条提交详情（含变更文件列表），可用 `repo` 指定仓库；不存在返回 404。"""
    return GitCommit(
        **await git_service.get_commit(session, owner, name, hash, repo)
    )


@router.put("/{name}/git", response_model=GitHistoryView, summary="覆盖保存项目 Git 历史")
async def save_git_history(
    name: str,
    payload: GitHistoryRequest,
    repo: str | None = Query(default=None, description="项目仓库 id；不传时使用项目下第一个仓库"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitHistoryView:
    """请求体 `{commits: [...]}`，最多 2000 条；每条包含 `hash/parents/author/authoredAt/subject/refs`，`authoredAt` 必须是带时区的 ISO 8601 时间。按 hash 去重并按作者时间倒序保存，`importedAt` 由服务端维护。"""
    return GitHistoryView(
        **await git_service.save_history(session, owner, name, repo, payload)
    )


@router.delete("/{name}/git", status_code=204, summary="清空项目 Git 历史")
async def delete_git_history(
    name: str,
    repo: str | None = Query(default=None, description="项目仓库 id；不传时使用项目下第一个仓库"),
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """清空指定仓库（不传 `repo` 时清空全部仓库）已导入的 Git 历史，需要 `?confirm=true`。"""
    await git_service.delete_history(session, owner, name, repo)
    return Response(status_code=204)


@router.post("/{name}/local-sync", response_model=LocalSyncResult, summary="同步本地仓库资料")
async def sync_project_local(
    name: str,
    payload: LocalSyncRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> LocalSyncResult:
    """从项目仓库的 `localPath` 同步资料到项目：body `{repo?, agents?, skills?}`，默认同时同步 AGENTS.md 与 Skill；返回 `{agents, skills, warnings, root}`。"""
    from app.modules.projects import local_sync

    return LocalSyncResult(
        **await local_sync.sync_local(
            session,
            owner,
            name,
            payload.repo,
            sync_agents=payload.agents,
            sync_skills=payload.skills,
        )
    )


@router.post("/{name}/git/sync", response_model=GitSyncResult, summary="从本地仓库同步 Git 历史")
async def sync_git_history(
    name: str,
    payload: GitSyncRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitSyncResult:
    """在项目仓库 `localPath` 执行 `git log` 并写回项目 Git 历史：body `{repo?}`，返回 `{repo, name, commitCount, importedAt}`。需要服务端开启 `LOCAL_GIT_ENABLED` 且本地目录可读。"""
    from app.modules.projects import git_sync

    return GitSyncResult(
        **await git_sync.sync_repo(session, owner, name, payload.repo)
    )
