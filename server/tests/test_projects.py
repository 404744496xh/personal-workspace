from tests.helpers import PREFIX, project_payload


async def test_missing_token_is_rejected(anon_client):
    response = await anon_client.get(f"{PREFIX}/projects")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_create_project_defaults(client):
    response = await client.post(f"{PREFIX}/projects", json={"title": "  只有标题  "})
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "只有标题"
    assert body["status"] == "NOT_STARTED"
    assert body["modules"] == []
    assert body["source"] == "USER"
    assert body["reportExcluded"] is False
    assert len(body["statusHistory"]) == 1
    assert body["statusHistory"][0]["status"] == "NOT_STARTED"


async def test_list_projects_is_scoped_to_owner(client):
    created = await client.post(f"{PREFIX}/projects", json=project_payload())
    assert created.status_code == 200

    response = await client.get(f"{PREFIX}/projects")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["name"] == created.json()["name"]
    assert items[0]["modules"] == ["后端", "前端"]


async def test_status_change_appends_history(client):
    created = await client.post(f"{PREFIX}/projects", json=project_payload(status="DEV"))
    name = created.json()["name"]

    updated = await client.put(
        f"{PREFIX}/projects/{name}", json=project_payload(status="TEST")
    )
    assert updated.status_code == 200
    history = updated.json()["statusHistory"]
    assert [item["status"] for item in history] == ["DEV", "TEST"]

    # 状态没变时不重复追加
    again = await client.put(
        f"{PREFIX}/projects/{name}", json=project_payload(status="TEST")
    )
    assert len(again.json()["statusHistory"]) == 2


async def test_status_history_must_match_current_status(client):
    created = await client.post(f"{PREFIX}/projects", json=project_payload())
    name = created.json()["name"]

    response = await client.put(
        f"{PREFIX}/projects/{name}",
        json=project_payload(
            status="TEST",
            statusHistory=[
                {"status": "DEV", "startedAt": "2026-01-01T00:00:00+08:00"},
                {"status": "TEST", "startedAt": "2026-02-01T00:00:00+08:00"},
            ],
        ),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "TEST"

    mismatch = await client.put(
        f"{PREFIX}/projects/{name}",
        json=project_payload(
            status="RELEASED",
            statusHistory=[
                {"status": "DEV", "startedAt": "2026-01-01T00:00:00+08:00"},
                {"status": "TEST", "startedAt": "2026-02-01T00:00:00+08:00"},
            ],
        ),
    )
    assert mismatch.status_code == 400
    assert "状态时间线" in mismatch.json()["error"]["message"]


async def test_rename_module_moves_todos(client):
    project = await client.post(f"{PREFIX}/projects", json=project_payload(modules=["后端"]))
    name = project.json()["name"]
    todo = await client.post(
        f"{PREFIX}/todos",
        json={
            "title": "接口",
            "priority": "HIGH",
            "project": name,
            "module": "后端",
        },
    )
    assert todo.status_code == 200

    renamed = await client.put(
        f"{PREFIX}/projects/{name}/modules/rename", json={"from": "后端", "to": "服务端"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["modules"] == ["服务端"]

    fetched = await client.get(f"{PREFIX}/todos/{todo.json()['name']}")
    assert fetched.json()["module"] == "服务端"


async def test_delete_project_with_todos_conflicts(client):
    project = await client.post(f"{PREFIX}/projects", json=project_payload())
    name = project.json()["name"]
    await client.post(
        f"{PREFIX}/todos", json={"title": "任务", "priority": "LOW", "project": name}
    )

    response = await client.delete(f"{PREFIX}/projects/{name}")
    assert response.status_code == 409
    assert "1 个待办" in response.json()["error"]["message"]


async def test_delete_empty_project(client):
    project = await client.post(f"{PREFIX}/projects", json=project_payload())
    name = project.json()["name"]

    response = await client.delete(f"{PREFIX}/projects/{name}")
    assert response.status_code == 204
    assert (await client.get(f"{PREFIX}/projects")).json() == []
