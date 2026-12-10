import base64

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.db import get_session
from app.schemas.skill import (
    SkillImportResult,
    SkillProjectsRequest,
    SkillUpsertRequest,
    SkillView,
)
from app.services import skills

router = APIRouter(prefix="/skills", tags=["skills"])


def _attachment_header(filename: str) -> str:
    # 文件名可能是中文，HTTP 头只能是 latin-1，按 RFC 5987 编码
    from urllib.parse import quote

    return f"attachment; filename*=UTF-8''{quote(filename)}"


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[dict])
async def list_skills(
    keyword: str = "",
    project: str = "",
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    rows = await skills.list_skills(
        session, owner, keyword.strip()[:200], project.strip()
    )
    return [skills.skill_summary(row) for row in rows]


@router.post("", response_model=SkillImportResult)
async def import_skill_zip(
    file: UploadFile = File(...),
    overwrite: bool = Query(default=False),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillImportResult:
    data = await file.read(skills.MAX_ZIP_BYTES + 1)
    if len(data) > skills.MAX_ZIP_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    result = await skills.import_zip(session, owner, data, overwrite)
    return SkillImportResult(**result)


@router.get("/{name}", response_model=SkillView)
async def get_skill(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    return SkillView(**skills.skill_view(await skills.get_skill(session, owner, name)))


@router.put("/{name}", response_model=SkillView)
async def update_skill(
    name: str,
    payload: SkillUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    updated = await skills.update_skill(session, owner, name, payload)
    return SkillView(**skills.skill_view(updated))


@router.put("/{name}/projects", response_model=SkillView)
async def update_skill_projects(
    name: str,
    payload: SkillProjectsRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    updated = await skills.update_projects(session, owner, name, payload.projects)
    return SkillView(**skills.skill_view(updated))


@router.delete("/{name}", status_code=204)
async def delete_skill(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    await skills.delete_skill(session, owner, name)
    return None


@router.get("/{name}/download")
async def download_skill(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    skill = await skills.get_skill(session, owner, name)
    payload = skills.build_zip(skill)
    return Response(
        content=payload,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": _attachment_header(f"{skill.slug or skill.name}.zip")
        },
    )


@router.get("/{name}/file")
async def download_skill_file(
    name: str,
    path: str | None = Query(default=None),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if not path:
        raise ApiError.bad_request("缺少文件路径")
    skill = await skills.get_skill(session, owner, name)
    item = skills.find_file(skill, path)
    if item.get("text", True):
        payload = (item.get("content") or "").encode("utf-8")
    else:
        payload = base64.b64decode(item.get("content") or "")
    return Response(
        content=payload, media_type=item.get("contentType") or "application/octet-stream"
    )
