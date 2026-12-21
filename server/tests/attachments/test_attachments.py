import hashlib
import io
import json
import re
import zipfile

from httpx import ASGITransport, AsyncClient

from app.modules.attachments import service as attachments
from tests.helpers import PREFIX, note_payload


def _cookie_client(app) -> AsyncClient:
    # 注册账号走 Cookie 身份；带 Bearer 会优先映射到旧令牌 owner
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_upload_text_extracts_and_serves(client):
    payload = "# 需求\n\nRAG 先记住这段文本。".encode()
    response = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("需求.md", payload, "text/markdown")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["url"] == f"/attachments/{body['id']}"
    assert body["textStatus"] == "ready"
    assert body["filename"] == "需求.md"

    served = await client.get(body["url"])
    assert served.status_code == 200
    assert served.content == payload

    text = await client.get(f"{PREFIX}/attachments/{body['id']}/text")
    assert text.status_code == 200
    assert "RAG 先记住这段文本" in text.json()["text"]


async def test_attachment_is_owner_scoped(app):
    async with _cookie_client(app) as alice:
        await alice.post(
            f"{PREFIX}/auth/register",
            json={"username": "alice", "password": "secret12345"},
        )
        uploaded = (
            await alice.post(
                f"{PREFIX}/attachments",
                files={"file": ("a.txt", b"alice only", "text/plain")},
            )
        ).json()

    async with _cookie_client(app) as bob:
        await bob.post(
            f"{PREFIX}/auth/register",
            json={"username": "bob", "password": "secret12345"},
        )
        assert (await bob.get(uploaded["url"])).status_code == 404
        assert (await bob.get(f"{PREFIX}/attachments/{uploaded['id']}/text")).status_code == 404


async def test_same_content_is_deduplicated(client):
    first = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("one.txt", b"same bytes", "text/plain")},
    )
    second = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("two.txt", b"same bytes", "text/plain")},
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    listed = (await client.get(f"{PREFIX}/attachments")).json()
    assert [item["id"] for item in listed].count(first.json()["id"]) == 1


async def test_image_attachment_marks_unsupported(client):
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    uploaded = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("dot.png", payload, "image/png")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["textStatus"] == "unsupported"
    served = await client.get(uploaded.json()["url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.headers["content-disposition"].startswith("inline")


async def test_legacy_upload_requires_login(app, client, anon_client):
    storage = app.state.storage
    storage.write("uploads/legacy.png", b"\x89PNG\r\n\x1a\n" + b"1" * 16)

    served = await client.get("/uploads/legacy.png")
    assert served.status_code == 200
    assert served.content.startswith(b"\x89PNG")
    assert (await anon_client.get("/uploads/legacy.png")).status_code == 401


async def test_backfill_legacy_uploads(app):
    storage = app.state.storage
    storage.write("uploads/history.md", "# 历史\n\n旧附件内容".encode())

    async with app.state.db.sessionmaker() as session:
        store = app.state.attachment_store
        first = await attachments.backfill_legacy(session, "tester", store)
        assert first["indexed"] == 1
        second = await attachments.backfill_legacy(session, "tester", store)
        assert second["indexed"] == 0
        row = await attachments.find_legacy(session, "tester", "history.md")
        assert row is not None
        assert row.origin == "LEGACY"
        assert row.text_status == "ready"
        assert "旧附件内容" in (row.text or "")


async def test_backup_roundtrip_rewrites_attachment_urls(app):
    async with _cookie_client(app) as alice:
        await alice.post(
            f"{PREFIX}/auth/register",
            json={"username": "alice2", "password": "secret12345"},
        )
        uploaded = (
            await alice.post(
                f"{PREFIX}/attachments",
                files={"file": ("方案.txt", b"backup me", "text/plain")},
            )
        ).json()
        await alice.post(
            f"{PREFIX}/notes",
            json=note_payload(title="带附件", content=f"[方案]({uploaded['url']})"),
        )
        export = await alice.get(f"{PREFIX}/backup")
        assert export.status_code == 200

    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert any(item.get("attachmentId") for item in manifest["attachments"])

    async with _cookie_client(app) as bob:
        await bob.post(
            f"{PREFIX}/auth/register",
            json={"username": "bob2", "password": "secret12345"},
        )
        imported = await bob.post(
            f"{PREFIX}/backup",
            params={"replace": "true"},
            files={"file": ("backup.zip", export.content, "application/zip")},
        )
        assert imported.status_code == 200
        notes = (await bob.get(f"{PREFIX}/notes")).json()
        assert len(notes) == 1
        detail = (await bob.get(f"{PREFIX}/notes/{notes[0]['name']}")).json()
        match = re.search(r"/attachments/([0-9a-f-]{36})", detail["content"])
        assert match is not None
        assert match.group(1) != uploaded["id"]
        served = await bob.get(match.group(0))
        assert served.status_code == 200
        assert served.content == b"backup me"


async def test_presign_local_backend_uses_proxy(client):
    payload = b"presign me"
    response = await client.post(
        f"{PREFIX}/attachments/presign",
        json={
            "filename": "a.txt",
            "contentType": "text/plain",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    )
    assert response.status_code == 200
    assert response.json()["mode"] == "proxy"


async def test_presign_returns_existing_attachment(client):
    payload = b"already uploaded"
    uploaded = (
        await client.post(
            f"{PREFIX}/attachments",
            files={"file": ("a.txt", payload, "text/plain")},
        )
    ).json()
    response = await client.post(
        f"{PREFIX}/attachments/presign",
        json={
            "filename": "b.txt",
            "contentType": "text/plain",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "existing"
    assert body["url"] == uploaded["url"]
    assert body["attachment"]["id"] == uploaded["id"]
