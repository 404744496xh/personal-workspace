from tests.helpers import PREFIX, note_payload, project_payload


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

    response = await client.get(f"{PREFIX}/search", params={"q": "培训"})
    assert response.status_code == 200
    body = response.json()
    assert body["q"] == "培训"
    kinds = [hit["type"] for hit in body["hits"]]
    assert kinds == ["todo", "project", "command", "note"]
    todo_hit = body["hits"][0]
    assert todo_hit["meta"] == "培训系统 / 考试"
    assert body["hits"][1]["meta"] == "1 个标签 · 开发中"
    assert body["hits"][2]["meta"] == "开发"
    assert body["hits"][3]["meta"] == "培训系统"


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
