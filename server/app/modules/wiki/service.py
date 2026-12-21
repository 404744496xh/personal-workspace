"""项目架构页读写。

按 (owner, project, slug) 唯一；生成方用固定 slug 覆盖，同一项目不会因为重生成堆多行。
"""

import re
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import isoformat, utcnow
from app.core.errors import ApiError
from app.modules.projects.models import Project
from app.modules.wiki.models import ProjectWiki, ProjectWikiState
from app.modules.wiki.schemas import WikiPageUpsertRequest

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
KIND_ORDER = {"overview": 0, "domain": 1, "flow": 2, "state": 3, "module": 4, "data": 5, "schema": 6}


def _sort_key(page: ProjectWiki) -> tuple[int, int, int, str]:
    match = re.search(r"(\d+)$", page.slug)
    index = int(match.group(1)) if match else 0
    is_doc = 1 if page.slug.startswith("doc-") else 0
    return (KIND_ORDER.get(page.kind, 9), index, is_doc, page.slug)


async def _require_project(
    session: AsyncSession, owner: str, project: str
) -> Project:
    row = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project)
    )
    if row is None:
        raise ApiError.not_found()
    return row


def validate_slug(slug: str) -> str:
    text = (slug or "").strip()
    if not SLUG_PATTERN.fullmatch(text):
        raise ApiError.bad_request(
            "slug 只能用小写字母、数字、点、下划线和连字符，且不超过 64 位"
        )
    return text


async def list_pages(
    session: AsyncSession, owner: str, project: str
) -> list[ProjectWiki]:
    await _require_project(session, owner, project)
    rows = await session.scalars(
        select(ProjectWiki).where(
            ProjectWiki.owner == owner, ProjectWiki.project == project
        )
    )
    # 总览在前；同类里按页面序号排，图在说明文档之前
    return sorted(rows, key=_sort_key)


async def get_page(
    session: AsyncSession, owner: str, project: str, slug: str
) -> ProjectWiki:
    page = await session.scalar(
        select(ProjectWiki).where(
            ProjectWiki.owner == owner,
            ProjectWiki.project == project,
            ProjectWiki.slug == slug,
        )
    )
    if page is None:
        raise ApiError.not_found()
    return page


async def save_page(
    session: AsyncSession,
    owner: str,
    project: str,
    slug: str,
    payload: WikiPageUpsertRequest,
) -> ProjectWiki:
    await _require_project(session, owner, project)
    clean = validate_slug(slug)
    page = await session.scalar(
        select(ProjectWiki).where(
            ProjectWiki.owner == owner,
            ProjectWiki.project == project,
            ProjectWiki.slug == clean,
        )
    )
    if page is None:
        page = ProjectWiki(
            name=str(uuid4()),
            owner=owner,
            project=project,
            slug=clean,
            title=payload.title.strip(),
            kind=payload.kind,
            module=(payload.module or "").strip() or None,
            summary=(payload.summary or "").strip() or None,
            html=payload.html,
            repo=(payload.repo or "").strip() or None,
            revision=(payload.revision or "").strip() or None,
            generated_at=utcnow(),
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(page)
    else:
        page.title = payload.title.strip()
        page.kind = payload.kind
        page.module = (payload.module or "").strip() or None
        page.summary = (payload.summary or "").strip() or None
        page.html = payload.html
        page.repo = (payload.repo or "").strip() or None
        page.revision = (payload.revision or "").strip() or None
        page.generated_at = utcnow()
        page.updated_at = utcnow()
    await session.commit()
    await session.refresh(page)
    return page


async def delete_page(
    session: AsyncSession, owner: str, project: str, slug: str
) -> None:
    page = await get_page(session, owner, project, slug)
    await session.delete(page)
    await session.commit()


def page_summary(page: ProjectWiki) -> dict:
    return {
        "name": page.name,
        "project": page.project,
        "slug": page.slug,
        "title": page.title,
        "kind": page.kind,
        "module": page.module,
        "summary": page.summary,
        "repo": page.repo,
        "revision": page.revision,
        "generated_at": isoformat(page.generated_at) or "",
        "updated_at": isoformat(page.updated_at) or "",
    }


def page_detail(page: ProjectWiki) -> dict:
    data = page_summary(page)
    data["html"] = page.html or ""
    return data


async def get_state(
    session: AsyncSession, owner: str, project: str, repo: str
) -> ProjectWikiState | None:
    return await session.scalar(
        select(ProjectWikiState).where(
            ProjectWikiState.owner == owner,
            ProjectWikiState.project == project,
            ProjectWikiState.repo == repo,
        )
    )


async def save_state(
    session: AsyncSession,
    owner: str,
    project: str,
    repo: str,
    revision: str,
    inventory: dict,
) -> ProjectWikiState:
    row = await get_state(session, owner, project, repo)
    if row is None:
        row = ProjectWikiState(
            name=str(uuid4()),
            owner=owner,
            project=project,
            repo=repo,
            revision=revision,
            inventory=inventory,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(row)
    else:
        row.revision = revision
        row.inventory = inventory
        row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return row
