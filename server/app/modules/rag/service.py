"""RAG：笔记/附件切块与 BM25 检索。

个人数据量级下先用纯 Python BM25，避免强依赖 pgvector；检索与分块解耦，
以后换 embedding + pgvector 只替换检索实现，分块表和接口不变。
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.attachments.models import Attachment
from app.modules.notebook.models import NotebookNote
from app.modules.notes.models import Note
from app.modules.rag.models import Chunk

logger = logging.getLogger(__name__)

CHUNK_CHARS = 700
CHUNK_OVERLAP = 80
MIN_CHUNK_CHARS = 40
MAX_CHUNKS = 5000

WORD = re.compile(r"[a-z0-9_]+")
CJK = re.compile(r"[\u4e00-\u9fff]+")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+)$")


@dataclass
class Hit:
    chunk: Chunk
    score: float


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = WORD.findall(lowered)
    for run in CJK.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
            continue
        tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


def _split_blocks(text: str) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text or "") if block.strip()]
    result: list[str] = []
    for block in blocks:
        if len(block) <= CHUNK_CHARS:
            result.append(block)
            continue
        # 超长段落按行/句切，避免单块过大
        for piece in re.split(r"(?<=[。！？!?；;])|\n", block):
            piece = piece.strip()
            if piece:
                result.append(piece)
    return result


def chunk_text(text: str) -> list[str]:
    blocks = _split_blocks(text)
    chunks: list[str] = []
    heading = ""
    current: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal current, size
        content = "\n\n".join(current).strip()
        if len(content) >= MIN_CHUNK_CHARS or (content and not chunks):
            chunks.append(content)
        current = []
        size = 0

    for block in blocks:
        match = HEADING.match(block.splitlines()[0])
        if match:
            flush()
            heading = match.group(1).strip()
            current = [block]
            size = len(block)
            continue
        prefix = f"{heading}\n" if heading else ""
        candidate = f"{prefix}{block}".strip()
        if size and size + len(candidate) > CHUNK_CHARS:
            flush()
            if chunks:
                tail = chunks[-1][-CHUNK_OVERLAP:]
                current = [tail] if tail else []
                size = len(tail)
        current.append(candidate)
        size += len(candidate) + 2
    flush()
    return [chunk for chunk in chunks if chunk.strip()]


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def index_source(
    session: AsyncSession,
    owner: str,
    source_type: str,
    source_id: str,
    title: str,
    text: str,
) -> int:
    await session.execute(
        delete(Chunk).where(
            Chunk.owner == owner,
            Chunk.source_type == source_type,
            Chunk.source_id == source_id,
        )
    )
    pieces = chunk_text((text or "").strip())
    if not pieces and title:
        pieces = [title]
    elif title:
        # 标题拼进每个块，提升按标题检索的命中率；不要单独生成只有标题的碎块
        pieces = [piece if title in piece else f"{title}\n{piece}" for piece in pieces]
    for index, content in enumerate(pieces):
        session.add(
            Chunk(
                id=str(uuid4()),
                owner=owner,
                source_type=source_type,
                source_id=source_id,
                source_title=title[:200],
                chunk_index=index,
                content=content,
                token_count=len(tokenize(content)),
                content_hash=_hash(content),
            )
        )
    await session.commit()
    return len(pieces)


async def delete_source(
    session: AsyncSession, owner: str, source_type: str, source_id: str
) -> None:
    await session.execute(
        delete(Chunk).where(
            Chunk.owner == owner,
            Chunk.source_type == source_type,
            Chunk.source_id == source_id,
        )
    )
    await session.commit()


async def index_note(session: AsyncSession, note: Note | NotebookNote) -> int:
    return await index_source(
        session, note.owner, "note", note.name, note.title, note.content or ""
    )


async def index_attachment(session: AsyncSession, row: Attachment) -> int:
    if row.text_status not in {"ready", "truncated"} or not row.text:
        return 0
    return await index_source(session, row.owner, "attachment", row.id, row.filename, row.text)


async def safe_index_note(session: AsyncSession, note: Note | NotebookNote) -> None:
    try:
        await index_note(session, note)
    except Exception as error:  # noqa: BLE001 - 索引失败不能影响笔记保存
        await session.rollback()
        logger.warning("笔记索引失败：%s (%s)", note.name, error)


async def safe_index_attachment(session: AsyncSession, row: Attachment) -> None:
    try:
        await index_attachment(session, row)
    except Exception as error:  # noqa: BLE001 - 索引失败不能影响附件上传
        await session.rollback()
        logger.warning("附件索引失败：%s (%s)", row.id, error)


async def safe_delete_source(
    session: AsyncSession, owner: str, source_type: str, source_id: str
) -> None:
    try:
        await delete_source(session, owner, source_type, source_id)
    except Exception as error:  # noqa: BLE001 - 索引清理失败不影响删除
        await session.rollback()
        logger.warning("索引清理失败：%s/%s (%s)", source_type, source_id, error)


def _score(chunks: list[Chunk], query_tokens: list[str]) -> list[Hit]:
    if not chunks or not query_tokens:
        return []
    avg_len = sum(max(1, chunk.token_count) for chunk in chunks) / len(chunks)
    documents = [tokenize(f"{chunk.source_title}\n{chunk.content}") for chunk in chunks]
    doc_freq: dict[str, int] = {}
    for tokens in documents:
        for token in set(tokens):
            doc_freq[token] = doc_freq.get(token, 0) + 1
    total = len(chunks)
    query = list(dict.fromkeys(query_tokens))
    hits: list[Hit] = []
    for chunk, tokens in zip(chunks, documents, strict=False):
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        length = max(1, len(tokens))
        score = 0.0
        for token in query:
            freq = counts.get(token, 0)
            if not freq:
                continue
            df = doc_freq.get(token, 0)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            score += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * length / max(1.0, avg_len)))
        if score > 0:
            hits.append(Hit(chunk=chunk, score=score))
    hits.sort(key=lambda item: item.score, reverse=True)
    return hits


async def search(session: AsyncSession, owner: str, query: str, limit: int = 6) -> list[Hit]:
    rows = list(
        await session.scalars(
            select(Chunk)
            .where(Chunk.owner == owner)
            .order_by(Chunk.created_at.desc())
            .limit(MAX_CHUNKS)
        )
    )
    hits = _score(rows, tokenize(query))
    # 同一来源最多保留 2 块，避免一份长文档霸占上下文
    per_source: dict[tuple[str, str], int] = {}
    result: list[Hit] = []
    for hit in hits:
        key = (hit.chunk.source_type, hit.chunk.source_id)
        if per_source.get(key, 0) >= 2:
            continue
        per_source[key] = per_source.get(key, 0) + 1
        result.append(hit)
        if len(result) >= limit:
            break
    return result


async def reindex_all(session: AsyncSession, owner: str) -> dict[str, int]:
    await session.execute(delete(Chunk).where(Chunk.owner == owner))
    await session.commit()
    notes: list[Note | NotebookNote] = list(
        await session.scalars(select(Note).where(Note.owner == owner))
    )
    notes.extend(
        await session.scalars(
            select(NotebookNote).where(NotebookNote.owner == owner)
        )
    )
    attachments = list(
        await session.scalars(
            select(Attachment).where(
                Attachment.owner == owner,
                Attachment.text_status.in_(("ready", "truncated")),
            )
        )
    )
    chunks = 0
    for note in notes:
        chunks += await index_note(session, note)
    for row in attachments:
        chunks += await index_attachment(session, row)
    return {"notes": len(notes), "attachments": len(attachments), "chunks": chunks}

