from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.views import project_view
from app.db import get_session
from app.schemas.agents import ProjectAgentsRequest, ProjectAgentsView
from app.schemas.git_history import GitHistoryRequest, GitHistoryView
from app.schemas.project import ModuleRenameRequest, ProjectUpsertRequest, ProjectView
from app.services import agents as agents_service
from app.services import git_history as git_service
from app.services import projects as service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectView])
async def list_projects(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectView]:
    return [project_view(item) for item in await service.list_projects(session, owner)]


@router.post("", response_model=ProjectView)
async def create_project(
    payload: ProjectUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    return project_view(await service.create_project(session, owner, payload))


@router.put("/{name}", response_model=ProjectView)
async def update_project(
    name: str,
    payload: ProjectUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    return project_view(await service.update_project(session, owner, name, payload))


@router.put("/{name}/modules/rename", response_model=ProjectView)
async def rename_module(
    name: str,
    payload: ModuleRenameRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectView:
    return project_view(
        await service.rename_module(session, owner, name, payload.from_module, payload.to)
    )


@router.delete("/{name}", status_code=204)
async def delete_project(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.delete_project(session, owner, name)
    return Response(status_code=204)


@router.get("/{name}/agents", response_model=ProjectAgentsView)
async def get_agents(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectAgentsView:
    return ProjectAgentsView(
        **await agents_service.get_agents(session, owner, name)
    )


@router.put("/{name}/agents", response_model=ProjectAgentsView)
async def save_agents(
    name: str,
    payload: ProjectAgentsRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> ProjectAgentsView:
    return ProjectAgentsView(
        **await agents_service.save_agents(session, owner, name, payload.content)
    )


@router.get("/{name}/git", response_model=GitHistoryView)
async def get_git_history(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitHistoryView:
    return GitHistoryView(**await git_service.get_history(session, owner, name))


@router.put("/{name}/git", response_model=GitHistoryView)
async def save_git_history(
    name: str,
    payload: GitHistoryRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> GitHistoryView:
    return GitHistoryView(
        **await git_service.save_history(session, owner, name, payload)
    )


@router.delete("/{name}/git", status_code=204)
async def delete_git_history(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await git_service.delete_history(session, owner, name)
    return Response(status_code=204)
