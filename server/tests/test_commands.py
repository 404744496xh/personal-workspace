from tests.helpers import PREFIX, project_payload


async def test_command_crud(client):
    created = await client.post(
        f"{PREFIX}/commands",
        json={
            "title": "启动服务",
            "command": "uv run uvicorn",
            "note": "本地",
            "category": "开发",
            "tags": ["python"],
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["category"] == "开发"
    assert body["project"] is None

    listed = (await client.get(f"{PREFIX}/commands")).json()
    assert len(listed) == 1

    updated = await client.put(
        f"{PREFIX}/commands/{body['name']}",
        json={"title": "启动", "command": "uv run", "category": "  "},
    )
    assert updated.status_code == 200
    assert updated.json()["category"] is None

    assert (
        await client.delete(f"{PREFIX}/commands/{body['name']}", params={"confirm": "true"})
    ).status_code == 204
    assert (await client.get(f"{PREFIX}/commands/{body['name']}")).status_code == 404


async def test_command_project_must_exist(client):
    response = await client.post(
        f"{PREFIX}/commands",
        json={"title": "x", "command": "y", "project": "missing"},
    )
    assert response.status_code == 404

    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    ok = await client.post(
        f"{PREFIX}/commands",
        json={"title": "x", "command": "y", "project": project["name"]},
    )
    assert ok.status_code == 200
    assert ok.json()["project"] == project["name"]
