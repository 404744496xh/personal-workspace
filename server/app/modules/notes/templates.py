"""文档模板的读写与校验。"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.modules.notes.models import NoteTemplateSet

MAX_TEMPLATES = 20
MAX_NAME = 50
MAX_CONTENT = 8000


def normalize(templates: list[dict] | None) -> list[dict]:
    if not templates:
        return []
    if len(templates) > MAX_TEMPLATES:
        raise ApiError.bad_request(f"文档模板最多 {MAX_TEMPLATES} 个")
    result: list[dict] = []
    names: set[str] = set()
    for template in templates:
        if not isinstance(template, dict):
            raise ApiError.bad_request("模板内容不能为空")
        name = str(template.get("name") or "").strip()
        content = str(template.get("content") or "").strip()
        if not name:
            raise ApiError.bad_request("模板名称不能为空")
        if len(name) > MAX_NAME:
            raise ApiError.bad_request(f"模板名称不能超过 {MAX_NAME} 个字符")
        if not content:
            raise ApiError.bad_request("模板内容不能为空")
        if len(content) > MAX_CONTENT:
            raise ApiError.bad_request(f"单个模板内容不能超过 {MAX_CONTENT} 个字符")
        if name in names:
            raise ApiError.bad_request(f"模板名称不能重复：{name}")
        names.add(name)
        result.append({"name": name, "content": content})
    return result


async def get_templates(session: AsyncSession, owner: str) -> list[dict] | None:
    try:
        row = await session.scalar(
            select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
        )
    except Exception:  # noqa: BLE001 - 存储异常时按「没有模板」处理
        return None
    if row is None or row.templates is None:
        return None
    return [
        {"name": item.get("name", "").strip(), "content": item.get("content", "").strip()}
        for item in row.templates
        if isinstance(item, dict)
        and (item.get("name") or "").strip()
        and (item.get("content") or "").strip()
    ]


async def save_templates(
    session: AsyncSession, owner: str, templates: list[dict] | None
) -> list[dict]:
    normalized = normalize(templates)
    row = await session.scalar(
        select(NoteTemplateSet).where(NoteTemplateSet.owner == owner)
    )
    if row is None:
        session.add(NoteTemplateSet(owner=owner, templates=normalized))
    else:
        row.templates = normalized
    await session.commit()
    return normalized
