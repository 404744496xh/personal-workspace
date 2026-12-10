from tests.helpers import PREFIX, note_payload


async def test_note_crud_and_excerpt(client):
    created = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(title="周会记录", content="# 标题\n\n第一段内容。\n\n第二段。"),
    )
    assert created.status_code == 200
    body = created.json()
    assert body["title"] == "周会记录"
    assert body["todos"] == []
    assert body["updatedAt"].endswith("Z")

    items = (await client.get(f"{PREFIX}/notes", params={"keyword": "第一段"})).json()
    assert len(items) == 1
    assert "第一段" in items[0]["excerpt"]

    updated = await client.put(
        f"{PREFIX}/notes/{body['name']}",
        json=note_payload(title="周会记录", content="改过的内容", tags=["会议"]),
    )
    assert updated.json()["tags"] == ["会议"]


async def test_import_from_post_keeps_single_note(client):
    first = await client.post(
        f"{PREFIX}/notes",
        params={"linkPost": "hello-world"},
        json=note_payload(title="导入标题", content="正文一", project="p1"),
    )
    assert first.status_code == 200
    name = first.json()["name"]

    second = await client.post(
        f"{PREFIX}/notes",
        params={"linkPost": "hello-world"},
        json=note_payload(title="新标题", content="正文二"),
    )
    assert second.status_code == 200
    assert second.json()["name"] == name
    assert second.json()["title"] == "新标题"
    assert second.json()["content"] == "正文二"

    items = (await client.get(f"{PREFIX}/notes")).json()
    assert len(items) == 1


async def test_invalid_post_name_rejected(client):
    response = await client.post(
        f"{PREFIX}/notes",
        params={"linkPost": "Bad Name!"},
        json=note_payload(),
    )
    assert response.status_code == 400
    assert "文章标识" in response.json()["error"]["message"]


async def test_delete_note_requires_confirm(client):
    created = await client.post(f"{PREFIX}/notes", json=note_payload())
    name = created.json()["name"]

    assert (await client.delete(f"{PREFIX}/notes/{name}")).status_code == 400
    assert (
        await client.delete(f"{PREFIX}/notes/{name}", params={"confirm": "true"})
    ).status_code == 204
    assert (await client.get(f"{PREFIX}/notes/{name}")).status_code == 404


async def test_deleting_todo_removes_note_reference(client):
    todo = await client.post(
        f"{PREFIX}/todos", json={"title": "任务", "priority": "LOW"}
    )
    todo_name = todo.json()["name"]
    note = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(todos=[todo_name]),
    )
    assert note.json()["todos"] == [todo_name]

    await client.delete(f"{PREFIX}/todos/{todo_name}", params={"confirm": "true"})
    refreshed = await client.get(f"{PREFIX}/notes/{note.json()['name']}")
    assert refreshed.json()["todos"] == []
