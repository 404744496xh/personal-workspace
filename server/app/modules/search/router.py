from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.core.errors import ApiError
from app.modules.search import service as search_service
from app.modules.search.schemas import SearchResponse

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponse, summary="全局搜索")
async def search(
    q: str = Query(default="", description="搜索关键词，最长 100 字符"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    """按关键词 `q`（最长 100 字）搜索当前用户数据；命中类型按固定顺序返回：`todo`、`project`、`command`、`note`、`diagram`、`api`，每类最多 8 条。API 请求匹配标题、URL、方法与分组；`meta` 为项目标题或上下文说明。"""
    keyword = q.strip()
    if len(keyword) > 100:
        raise ApiError.bad_request("搜索关键词不能超过 100 个字符")
    hits = await search_service.search(session, owner, keyword)
    return SearchResponse(
        q=keyword,
        hits=[
            {
                "type": hit.type,
                "name": hit.name,
                "title": hit.title,
                "meta": hit.meta,
                "purpose": hit.purpose,
            }
            for hit in hits
        ],
    )
