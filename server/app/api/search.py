from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner
from app.api.errors import ApiError
from app.db import get_session
from app.schemas.search import SearchResponse
from app.services import search as search_service

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponse)
async def search(
    q: str = "",
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    keyword = q.strip()
    if len(keyword) > 100:
        raise ApiError.bad_request("搜索关键词不能超过 100 个字符")
    hits = await search_service.search(session, owner, keyword)
    return SearchResponse(
        q=keyword,
        hits=[
            {"type": hit.type, "name": hit.name, "title": hit.title, "meta": hit.meta}
            for hit in hits
        ],
    )
