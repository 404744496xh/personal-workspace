import io
import zipfile

from tests.helpers import PREFIX, note_payload, project_payload


# ---------------------------------------------------------------- test_skills.py
def skill_zip(skill_md: str = "# 测试技能\n\n说明文字", extra: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("SKILL.md", skill_md)
        if extra:
            archive.writestr("scripts/run.py", extra)
    return buffer.getvalue()


def skill_md(name: str, title: str) -> str:
    nl = chr(10)
    return "---" + nl + f"name: {name}" + nl + "---" + nl + nl + f"# {title}" + nl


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
    # slug 来自 frontmatter.name；中文标题会得到随机 slug，按插件行为不去重
    nl = chr(10)
    md = "---" + nl + "name: skill-a" + nl + "---" + nl + nl + "# 技能A" + nl
    files = {"file": ("skill.zip", skill_zip(md), "application/zip")}
    await client.post(f"{PREFIX}/skills", files=files)

    again = await client.post(
        f"{PREFIX}/skills", files={"file": ("skill.zip", skill_zip(md), "application/zip")}
    )
    assert again.json()["skipped"][0]["reason"] == "同名Skill已存在"

    overwrite = await client.post(
        f"{PREFIX}/skills",
        params={"overwrite": "true"},
        files={"file": ("skill.zip", skill_zip(md), "application/zip")},
    )
    assert overwrite.json()["imported"][0]["slug"] == "skill-a"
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
        files={"file": ("a.zip", skill_zip(skill_md("skill-a", "技能A")), "application/zip")},
    )
    created = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("b.zip", skill_zip(skill_md("skill-b", "技能B")), "application/zip")},
    )
    target = created.json()["imported"][0]

    duplicate = await client.put(
        f"{PREFIX}/skills/{target['name']}",
        json={"title": "技能B", "slug": "skill-a"},
    )
    assert duplicate.status_code == 409
    assert "同名Skill" in duplicate.json()["error"]["message"]

    # 非法 slug 按插件规则直接拒绝
    invalid = await client.put(
        f"{PREFIX}/skills/{target['name']}",
        json={"title": "技能B", "slug": "技能A"},
    )
    assert invalid.status_code == 400

# ---------------------------------------------------------------- test_agents.py
async def test_agents_empty_then_saved(client):
    project = (await client.post(f"{PREFIX}/projects", json=project_payload())).json()
    name = project["name"]

    empty = await client.get(f"{PREFIX}/projects/{name}/agents")
    assert empty.status_code == 200
    assert empty.json() == {"project": name, "content": "", "updatedAt": None}

    saved = await client.put(
        f"{PREFIX}/projects/{name}/agents", json={"content": "# 说明\n内容"}
    )
    assert saved.status_code == 200
    assert saved.json()["content"] == "# 说明\n内容"
    assert saved.json()["updatedAt"]

    again = await client.put(
        f"{PREFIX}/projects/{name}/agents", json={"content": "覆盖"}
    )
    assert again.json()["content"] == "覆盖"


async def test_agents_missing_project(client):
    response = await client.get(f"{PREFIX}/projects/missing/agents")
    assert response.status_code == 404

# ---------------------------------------------------------------- test_search.py
async def test_search_across_types(client):
    project = (
        await client.post(
            f"{PREFIX}/projects", json=project_payload(title="培训系统", modules=["考试"])
        )
    ).json()
    await client.post(
        f"{PREFIX}/todos",
        json={
            "title": "修培训系统登录",
            "priority": "HIGH",
            "project": project["name"],
            "module": "考试",
        },
    )
    await client.post(
        f"{PREFIX}/commands",
        json={"title": "培训命令", "command": "run train", "category": "开发"},
    )
    await client.post(
        f"{PREFIX}/notes",
        json=note_payload(title="培训复盘", content="培训系统上线复盘", project=project["name"]),
    )
    await client.post(
        f"{PREFIX}/diagrams",
        json={"title": "培训流程图", "project": project["name"]},
    )
    await client.post(
        f"{PREFIX}/apis",
        json={
            "title": "上传接口",
            "project": project["name"],
            "groupName": "培训",
            "method": "POST",
            "url": "/api/upload",
            "bodyType": "none",
            "body": "",
        },
    )

    response = await client.get(f"{PREFIX}/search", params={"q": "培训"})
    assert response.status_code == 200
    body = response.json()
    assert body["q"] == "培训"
    kinds = [hit["type"] for hit in body["hits"]]
    assert kinds == ["todo", "project", "command", "note", "diagram", "api"]
    todo_hit = body["hits"][0]
    assert todo_hit["meta"] == "培训系统 / 考试"
    assert body["hits"][1]["meta"] == "1 个标签 · 开发中"
    assert body["hits"][2]["meta"] == "开发"
    assert body["hits"][3]["meta"] == "培训系统"
    assert body["hits"][5]["title"] == "上传接口"
    assert body["hits"][5]["meta"] == "培训系统"


async def test_search_empty_and_too_long(client):
    empty = await client.get(f"{PREFIX}/search", params={"q": "  "})
    assert empty.json() == {"q": "", "hits": []}

    too_long = await client.get(f"{PREFIX}/search", params={"q": "x" * 101})
    assert too_long.status_code == 400


async def test_search_excludes_dismissed_todos(client):
    await client.post(
        f"{PREFIX}/todos",
        json={"title": "忽略的培训", "priority": "LOW", "dismissed": True},
    )
    response = await client.get(f"{PREFIX}/search", params={"q": "培训"})
    assert response.json()["hits"] == []

# ---------------------------------------------------------------- test_changes.py
async def test_changes_record_and_filter(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    todo = (
        await client.post(
            f"{PREFIX}/todos",
            json={"title": "任务", "priority": "LOW", "project": project["name"]},
        )
    ).json()
    await client.post(f"{PREFIX}/notes", json=note_payload())

    response = await client.get(f"{PREFIX}/changes")
    assert response.status_code == 200
    body = response.json()
    kinds = [item["kind"] for item in body["changes"]]
    assert kinds.count("project") == 1
    assert kinds.count("todo") == 1
    assert kinds.count("note") == 1
    assert body["hasMore"] is False
    assert body["cursor"] is not None
    assert body["oldestSeq"] is not None

    first_seq = body["changes"][0]["seq"]
    filtered = await client.get(f"{PREFIX}/changes", params={"since": first_seq + 1})
    assert len(filtered.json()["changes"]) == 2

    await client.delete(
        f"{PREFIX}/todos/{todo['name']}", params={"confirm": "true"}
    )
    after = await client.get(f"{PREFIX}/changes", params={"since": body["cursor"]})
    assert after.json()["changes"][-1]["deleted"] is True


async def test_changes_param_validation(client):
    bad = await client.get(f"{PREFIX}/changes", params={"since": "x"})
    assert bad.status_code == 400
    assert "必须是整数" in bad.json()["error"]["message"]

    out = await client.get(f"{PREFIX}/changes", params={"limit": 0})
    assert out.status_code == 400
    assert "超出范围" in out.json()["error"]["message"]


async def test_import_large_skill_package(client):
    """带运行时依赖的技能包（如 archify）超过旧的 2MB / 200 文件上限也要能导入。"""
    buffer = io.BytesIO()
    nl = chr(10)
    md = "---" + nl + "name: big-skill" + nl + "---" + nl + nl + "# 大技能" + nl
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("SKILL.md", md)
        for index in range(250):
            archive.writestr(
                f"d{index // 50}/file-{index}.json",
                '{"pad": "' + "x" * 12000 + '"}',
            )

    response = await client.post(
        f"{PREFIX}/skills",
        files={"file": ("big.zip", buffer.getvalue(), "application/zip")},
    )
    assert response.status_code == 200
    imported = response.json()["imported"][0]
    assert imported["fileCount"] == 251
    assert imported["totalSize"] > 2 * 1024 * 1024

    # MCP 默认只拿文件清单，避免把整包内容塞进上下文
    detail = await client.get(
        f"{PREFIX}/skills/{imported['name']}", params={"includeFiles": "false"}
    )
    assert detail.status_code == 200
    files = detail.json()["files"]
    assert len(files) == 251
    assert all(item.get("content") is None for item in files)
    assert detail.json()["content"].startswith("---")

    full = await client.get(f"{PREFIX}/skills/{imported['name']}")
    assert full.json()["files"][0]["content"] != ""
