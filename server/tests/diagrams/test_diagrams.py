from tests.helpers import PREFIX, diagram_payload, project_payload


async def test_diagram_crud_and_module_rule(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload(modules=["后端"]))
    ).json()

    created = await client.post(
        f"{PREFIX}/diagrams",
        json=diagram_payload(
            title="登录流程",
            project=project["name"],
            module="后端",
        ),
    )
    assert created.status_code == 200
    body = created.json()
    assert body["project"] == project["name"]
    assert body["module"] == "后端"
    assert body["scene"].startswith('{"type":"excalidraw"')
    assert body["updatedAt"].endswith("Z")

    listed = (await client.get(f"{PREFIX}/diagrams")).json()
    assert len(listed) == 1
    assert "scene" not in listed[0]
    assert listed[0]["title"] == "登录流程"

    filtered = (
        await client.get(
            f"{PREFIX}/diagrams",
            params={"project": project["name"], "module": "后端", "keyword": "登录"},
        )
    ).json()
    assert len(filtered) == 1

    # 只传 scene 时其他字段保持不变
    updated = await client.put(
        f"{PREFIX}/diagrams/{body['name']}",
        json={"scene": '{"type":"excalidraw","elements":[{"id":"a"}],"appState":{}}'},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "登录流程"
    assert '"id":"a"' in updated.json()["scene"]

    # 清掉项目后模块也应清空
    cleared = await client.put(
        f"{PREFIX}/diagrams/{body['name']}",
        json={"project": None},
    )
    assert cleared.json()["project"] is None
    assert cleared.json()["module"] is None


async def test_diagram_delete_requires_confirm(client):
    created = await client.post(f"{PREFIX}/diagrams", json=diagram_payload())
    name = created.json()["name"]

    assert (await client.delete(f"{PREFIX}/diagrams/{name}")).status_code == 400
    assert (
        await client.delete(f"{PREFIX}/diagrams/{name}", params={"confirm": "true"})
    ).status_code == 204
    assert (await client.get(f"{PREFIX}/diagrams/{name}")).status_code == 404


async def test_diagram_tidies_todo_and_module_refs(client):
    project = (
        await client.post(
            f"{PREFIX}/projects", json=project_payload(modules=["后端", "前端"])
        )
    ).json()
    todo = (
        await client.post(
            f"{PREFIX}/todos",
            json={
                "title": "画流程图",
                "priority": "LOW",
                "project": project["name"],
                "module": "后端",
            },
        )
    ).json()
    created = await client.post(
        f"{PREFIX}/diagrams",
        json=diagram_payload(
            project=project["name"], module="后端", todos=[todo["name"]]
        ),
    )
    name = created.json()["name"]
    assert created.json()["todos"] == [todo["name"]]

    await client.delete(f"{PREFIX}/todos/{todo['name']}", params={"confirm": "true"})
    refreshed = (await client.get(f"{PREFIX}/diagrams/{name}")).json()
    assert refreshed["todos"] == []

    await client.put(
        f"{PREFIX}/projects/{project['name']}/modules/rename",
        json={"from": "后端", "to": "服务端"},
    )
    renamed = (await client.get(f"{PREFIX}/diagrams/{name}")).json()
    assert renamed["module"] == "服务端"

    await client.put(
        f"{PREFIX}/projects/{project['name']}",
        json=project_payload(modules=["前端"]),
    )
    removed = (await client.get(f"{PREFIX}/diagrams/{name}")).json()
    assert removed["module"] is None
