from tests.helpers import PREFIX, project_payload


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
