import base64

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.skills import service as skills
from app.modules.skills.schemas import (
    SkillImportResult,
    SkillProjectsRequest,
    SkillUpsertRequest,
    SkillView,
)

router = APIRouter(prefix="/skills", tags=["skills"])


def _attachment_header(filename: str) -> str:
    # 文件名可能是中文，HTTP 头只能是 latin-1，按 RFC 5987 编码
    from urllib.parse import quote

    return f"attachment; filename*=UTF-8''{quote(filename)}"


def require_confirm(confirm: bool = Query(default=False)) -> None:
    if not confirm:
        raise ApiError.bad_request("删除操作需要 confirm=true 二次确认")


@router.get("", response_model=list[dict], summary="查询 Skill 列表")
async def list_skills(
    keyword: str = Query(default="", description="按标题 / 说明 / slug 搜索的关键词"),
    project: str = Query(default="", description="按关联项目的 name 过滤"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """返回当前用户导入的 Skill 摘要与内置技能（`repo-wiki`、`archify`）；支持 `keyword` 与 `project` 过滤。内置技能 `builtin=true` 且对所有账号只读可见。"""
    rows = await skills.list_skills(
        session, owner, keyword.strip()[:200], project.strip()
    )
    return [skills.skill_summary(row) for row in rows]


@router.post("", response_model=SkillImportResult, summary="导入 Skill 压缩包")
async def import_skill_zip(
    file: UploadFile = File(...),
    overwrite: bool = Query(default=False, description="同名 slug 是否覆盖已存在的 Skill"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillImportResult:
    """multipart 字段 `file`（zip 最大 10MB），`overwrite=true` 时覆盖同名 slug。去掉共同外层目录后查找 `SKILL.md`（大小写不敏感）：根目录单个视为一个 Skill，否则按目录拆分。返回 `{total, imported, skipped}`。"""
    data = await file.read(skills.MAX_ZIP_BYTES + 1)
    if len(data) > skills.MAX_ZIP_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    result = await skills.import_zip(session, owner, data, overwrite)
    return SkillImportResult(**result)


@router.get("/{name}", response_model=SkillView, summary="查询 Skill 详情")
async def get_skill(
    name: str,
    # 大技能包（如 archify）默认只回文件清单，避免 MCP 一次吞下十几 MB
    include_files: bool = Query(default=True, alias="includeFiles", description="为 false 时只返回文件清单，不返回文件内容（适合读取大技能包）"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    """返回 Skill 元信息、`content`（SKILL.md 正文）与文件列表；`includeFiles=false` 时只返回文件清单（不含文件内容），适合 MCP 读取大技能包。"""
    view = skills.skill_view(await skills.get_skill(session, owner, name))
    if not include_files:
        view["files"] = [
            {key: value for key, value in item.items() if key != "content"}
            for item in view["files"]
        ]
    return SkillView(**view)


@router.put("/{name}", response_model=SkillView, summary="更新 Skill")
async def update_skill(
    name: str,
    payload: SkillUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    """更新元信息与 SKILL.md 正文；内置技能只读，修改返回 400 `BUILTIN_SKILL`。"""
    updated = await skills.update_skill(session, owner, name, payload)
    return SkillView(**skills.skill_view(updated))


@router.put("/{name}/projects", response_model=SkillView, summary="更新 Skill 关联项目")
async def update_skill_projects(
    name: str,
    payload: SkillProjectsRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SkillView:
    """请求体 `{projects: [...]}`，覆盖该 Skill 关联的项目列表；内置技能只读。"""
    updated = await skills.update_projects(session, owner, name, payload.projects)
    return SkillView(**skills.skill_view(updated))


@router.delete("/{name}", status_code=204, summary="删除 Skill")
async def delete_skill(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除指定 Skill，需要 `?confirm=true`；内置技能不可删除并返回 400 `BUILTIN_SKILL`。"""
    await skills.delete_skill(session, owner, name)
    return None


@router.get("/{name}/download", summary="下载 Skill 压缩包")
async def download_skill(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """把 Skill 打包为 zip 返回（文件名为 `<slug>.zip`）。内置技能同样可下载。"""
    skill = await skills.get_skill(session, owner, name)
    payload = skills.build_zip(skill)
    return Response(
        content=payload,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": _attachment_header(f"{skill.slug or skill.name}.zip")
        },
    )


@router.get("/{name}/file", summary="读取 Skill 单个文件")
async def download_skill_file(
    name: str,
    path: str | None = Query(default=None, description="Skill 包内文件相对路径，必填"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """按查询参数 `path` 返回指定文件内容（文本或二进制），用于预览或下载；`path` 为空返回 400。"""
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
