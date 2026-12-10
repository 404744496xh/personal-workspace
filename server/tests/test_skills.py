import io
import zipfile

from tests.helpers import PREFIX


def skill_zip(skill_md: str = "# 测试技能\n\n说明文字", extra: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("SKILL.md", skill_md)
        if extra:
            archive.writestr("scripts/run.py", extra)
    return buffer.getvalue()


async def test_import_zip_and_list(client):
    response = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("skill.zip", skill_zip(extra="print('hi')"), "application/zip")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["imported"][0]["title"] == "测试技能"
    assert body["skipped"] == []

    items = (await client.get(f"{PREFIX}/skills")).json()
    assert len(items) == 1
    assert items[0]["fileCount"] == 2

    detail = (await client.get(f"{PREFIX}/skills/{items[0]['name']}")).json()
    paths = {item["path"] for item in detail["files"]}
    assert paths == {"SKILL.md", "scripts/run.py"}


async def test_import_skips_existing_slug(client):
    files = {"file": ("skill.zip", skill_zip(), "application/zip")}
    await client.post(f"{PREFIX}/skills", files=files)

    again = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("skill.zip", skill_zip(), "application/zip")},
    )
    assert again.json()["skipped"][0]["reason"] == "同名Skill已存在"

    overwrite = await client.post(
        f"{PREFIX}/skills",
        params={"overwrite": "true"},
        files={
            "file": (
                "skill.zip",
                skill_zip("# 测试技能\n\n更新后的说明"),
                "application/zip",
            )
        },
    )
    assert overwrite.json()["imported"][0]["title"] == "测试技能"
    assert len((await client.get(f"{PREFIX}/skills")).json()) == 1


async def test_download_zip_and_file(client):
    created = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("skill.zip", skill_zip(extra="print('hi')"), "application/zip")},
    )
    name = created.json()["imported"][0]["name"]

    zip_response = await client.get(f"{PREFIX}/skills/{name}/download")
    assert zip_response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_response.content)) as archive:
        assert "SKILL.md" in archive.namelist()
        assert "scripts/run.py" in archive.namelist()

    file_response = await client.get(
        f"{PREFIX}/skills/{name}/file", params={"path": "scripts/run.py"}
    )
    assert file_response.status_code == 200
    assert file_response.text == "print('hi')"

    missing = await client.get(f"{PREFIX}/skills/{name}/file")
    assert missing.status_code == 400


async def test_update_slug_conflict(client):
    await client.post(
        f"{PREFIX}/skills",
        files={"file": ("a.zip", skill_zip("# 技能A"), "application/zip")},
    )
    created = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("b.zip", skill_zip("# 技能B"), "application/zip")},
    )
    target = created.json()["imported"][0]

    response = await client.put(
        f"{PREFIX}/skills/{target['name']}",
        json={"title": "技能B", "slug": "技能a"},
    )
    assert response.status_code == 409
    assert "同名Skill" in response.json()["error"]["message"]
