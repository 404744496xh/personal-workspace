from tests.helpers import PREFIX, note_payload


def _note(**overrides):
    payload = note_payload(
        title="培训系统考试",
        content="# 考试\n\n考试截止时间是 12 月 20 日，逾期不能提交。",
    )
    payload.update(overrides)
    return payload


async def test_chunk_text_keeps_heading_and_size():
    from app.modules.rag.service import CHUNK_CHARS, chunk_text

    text = (
        "# 第一节\n\n" + ("培训系统考试内容。" * 200) + "\n\n## 第二节\n\n" + ("附件说明。" * 100)
    )
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    assert all(len(chunk) <= CHUNK_CHARS + 200 for chunk in chunks)
    assert any("第一节" in chunk for chunk in chunks)


async def test_note_auto_index_and_search(client, app):
    await client.post(f"{PREFIX}/notes", json=_note())
    stats = (await client.get(f"{PREFIX}/rag/stats")).json()
    assert stats["chunks"] >= 1
    assert stats["sources"] == 1

    from app.modules.rag import service as rag

    async with app.state.db.sessionmaker() as session:
        hits = await rag.search(session, "tester", "考试截止时间", 3)
    assert hits
    assert "12 月 20 日" in hits[0].chunk.content


async def test_search_is_owner_scoped(app):
    from app.modules.rag import service as rag

    async with app.state.db.sessionmaker() as session:
        await rag.index_source(
            session, "alice", "note", "n1", "培训系统", "考试截止时间是 12 月 20 日"
        )
        assert await rag.search(session, "bob", "考试截止时间", 3) == []
        hits = await rag.search(session, "alice", "考试截止时间", 3)
        assert hits


async def test_delete_note_removes_chunks(client, app):
    created = (await client.post(f"{PREFIX}/notes", json=_note())).json()
    await client.delete(f"{PREFIX}/notes/{created['name']}", params={"confirm": "true"})
    stats = (await client.get(f"{PREFIX}/rag/stats")).json()
    assert stats["chunks"] == 0


async def test_attachment_text_is_indexed(client):
    uploaded = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("方案.md", "附件里写着部署窗口在周五晚上。".encode(), "text/markdown")},
    )
    assert uploaded.status_code == 200
    stats = (await client.get(f"{PREFIX}/rag/stats")).json()
    assert stats["chunks"] >= 1


async def test_reindex_rebuilds_chunks(client):
    await client.post(f"{PREFIX}/notes", json=_note())
    result = await client.post(f"{PREFIX}/rag/reindex")
    assert result.status_code == 200
    assert result.json()["notes"] == 1
    assert result.json()["chunks"] >= 1
