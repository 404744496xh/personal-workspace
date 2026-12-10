import io
import json
import zipfile

from tests.helpers import PREFIX, note_payload, project_payload


async def test_backup_roundtrip(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    await client.post(
        f"{PREFIX}/todos",
        json={"title": "任务", "priority": "LOW", "project": project["name"]},
    )
    await client.post(f"{PREFIX}/notes", json=note_payload(project=project["name"]))

    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200
    assert export.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == "personal-workspace-backup"
        assert manifest["version"] == "2"
        assert manifest["counts"]["projects"] == 1
        assert manifest["counts"]["todos"] == 1
        lines = archive.read("data.ndjson").decode().strip().splitlines()
    assert len(lines) == 4  # 项目、待办、文档、设置

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200
    assert imported.json() == {
        "todos": 1,
        "projects": 1,
        "commands": 0,
        "notes": 1,
        "skills": 0,
        "projectAgents": 0,
    }

    # replace 后数据没有被复制成两份
    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert len(projects) == 1
    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(todos) == 1
    # 项目名被重映射，待办仍指向新项目
    assert todos[0]["project"] == projects[0]["name"]


async def test_backup_rejects_unknown_zip(client):
    response = await client.post(
        f"{PREFIX}/backup",
        files={"file": ("bad.zip", b"not a zip", "application/zip")},
    )
    assert response.status_code == 400


async def test_image_upload(client):
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    response = await client.post(
        f"{PREFIX}/images",
        files={"file": ("dot.png", payload, "image/png")},
    )
    assert response.status_code == 200
    url = response.json()["url"]
    assert url.startswith("/uploads/")
    served = await client.get(url)
    assert served.status_code == 200
    assert served.content == payload


async def test_image_rejects_non_image(client):
    response = await client.post(
        f"{PREFIX}/images",
        files={"file": ("a.txt", b"text", "text/plain")},
    )
    assert response.status_code == 400
