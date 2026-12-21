"""RAG 索引：索引状态与重建索引。"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner
from app.modules.rag import service as rag
from app.modules.rag.models import Chunk
from app.modules.rag.schemas import RagReindexResult, RagStats

router = APIRouter(prefix="/rag", tags=["rag"])


@router.get("/stats", response_model=RagStats, summary="查询索引统计")
async def rag_stats(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> RagStats:
    """返回当前用户的已索引块数 `chunks` 与来源数 `sources`。"""
    chunks = (
        await session.scalar(select(func.count()).select_from(Chunk).where(Chunk.owner == owner))
        or 0
    )
    sources = (
        await session.scalar(
            select(func.count(func.distinct(Chunk.source_id))).where(Chunk.owner == owner)
        )
        or 0
    )
    return RagStats(chunks=chunks, sources=sources)


@router.post("/reindex", response_model=RagReindexResult, summary="重建当前用户检索索引")
async def rag_reindex(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> RagReindexResult:
    """重新切块并索引当前用户的文档与附件，返回 `{notes, attachments, chunks}`；当前使用纯 Python BM25（中文按字符 bigram），不依赖 pgvector。"""
    return RagReindexResult(**await rag.reindex_all(session, owner))

