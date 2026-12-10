from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.views import project_view
from app.db import get_session
from app.schemas.project import ModuleRenameRequest, ProjectUpsertRequest, ProjectView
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
