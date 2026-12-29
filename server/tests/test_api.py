from datetime import date, timedelta

from tests.helpers import PREFIX, note_payload, project_payload, todo_payload


# ---------------------------------------------------------------- test_health.py
async def test_healthz(client):
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

# ---------------------------------------------------------------- test_projects.py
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
    assert body["tags"] == []
    assert "reportExcluded" not in body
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
    note = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(title="接口文档", project=name, module="后端"),
    )
    assert note.status_code == 200
    before = (await client.get(f"{PREFIX}/changes")).json()["cursor"] or 0

    renamed = await client.put(
        f"{PREFIX}/projects/{name}/modules/rename", json={"from": "后端", "to": "服务端"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["modules"] == ["服务端"]

    fetched = await client.get(f"{PREFIX}/todos/{todo.json()['name']}")
    assert fetched.json()["module"] == "服务端"

    changes = (
        await client.get(f"{PREFIX}/changes", params={"since": str(before + 1)})
    ).json()["changes"]
    todo_change = next(
        item
        for item in changes
        if item["kind"] == "todo" and item["name"] == todo.json()["name"]
    )
    note_change = next(
        item
        for item in changes
        if item["kind"] == "note" and item["name"] == note.json()["name"]
    )
    assert todo_change["payload"]["module"] == "服务端"
    assert note_change["payload"]["module"] == "服务端"


async def test_removing_module_logs_related_changes(client):
    project = await client.post(
        f"{PREFIX}/projects", json=project_payload(modules=["后端", "前端"])
    )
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
    note = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(title="接口文档", project=name, module="后端"),
    )
    assert todo.status_code == 200 and note.status_code == 200
    before = (await client.get(f"{PREFIX}/changes")).json()["cursor"] or 0

    updated = await client.put(
        f"{PREFIX}/projects/{name}", json=project_payload(modules=["前端"])
    )
    assert updated.status_code == 200
    assert (await client.get(f"{PREFIX}/todos/{todo.json()['name']}")).json()["module"] is None

    changes = (
        await client.get(f"{PREFIX}/changes", params={"since": str(before + 1)})
    ).json()["changes"]
    todo_change = next(
        item
        for item in changes
        if item["kind"] == "todo" and item["name"] == todo.json()["name"]
    )
    note_change = next(
        item
        for item in changes
        if item["kind"] == "note" and item["name"] == note.json()["name"]
    )
    assert todo_change["payload"]["module"] is None
    assert note_change["payload"]["module"] is None


async def test_delete_project_with_todos_conflicts(client):
    project = await client.post(f"{PREFIX}/projects", json=project_payload())
    name = project.json()["name"]
    await client.post(
        f"{PREFIX}/todos", json={"title": "任务", "priority": "LOW", "project": name}
    )

    response = await client.delete(f"{PREFIX}/projects/{name}", params={"confirm": "true"})
    assert response.status_code == 409
    assert "1 个待办" in response.json()["error"]["message"]


async def test_delete_empty_project(app, client):
    from sqlalchemy import select

    from app.modules.projects.models import ProjectAgents

    project = await client.post(f"{PREFIX}/projects", json=project_payload())
    name = project.json()["name"]
    saved = await client.put(
        f"{PREFIX}/projects/{name}/agents", json={"content": "# 说明"}
    )
    assert saved.status_code == 200

    response = await client.delete(f"{PREFIX}/projects/{name}", params={"confirm": "true"})
    assert response.status_code == 204
    assert (await client.get(f"{PREFIX}/projects")).json() == []
    async with app.state.db.sessionmaker() as session:
        leftover = await session.scalar(
            select(ProjectAgents).where(ProjectAgents.project == name)
        )
        assert leftover is None

# ---------------------------------------------------------------- test_todos.py
async def create_project(client, **overrides):
    response = await client.post(f"{PREFIX}/projects", json=project_payload(**overrides))
    assert response.status_code == 200
    return response.json()


async def test_create_todo_freezes_project_status(client):
    project = await create_project(client, status="DEV")

    response = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(project=project["name"], module="后端"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["project"] == project["name"]
    assert body["module"] == "后端"
    assert body["projectStatus"] == "DEV"
    assert body["recurrence"] == "NONE"
    assert body["autoGenerated"] is False
    assert body["source"] == "USER"
    assert body["createdAt"].endswith("Z")


async def test_module_must_belong_to_project(client):
    # 和插件一致：标签不属于项目时丢弃标签，不阻断写入
    project = await create_project(client, modules=["后端"])
    response = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(project=project["name"], module="不存在"),
    )
    assert response.status_code == 200
    assert response.json()["module"] is None


async def test_list_filters_and_pagination(client):
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="高优先级", priority="HIGH"))
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="低优先级", priority="LOW"))
    await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(title="已忽略", priority="LOW", dismissed=True),
    )

    all_items = await client.get(f"{PREFIX}/todos", params={"size": 2})
    assert all_items.json()["total"] == 3
    assert len(all_items.json()["items"]) == 2

    open_items = await client.get(f"{PREFIX}/todos", params={"status": "open"})
    assert open_items.json()["total"] == 2

    dismissed = await client.get(f"{PREFIX}/todos", params={"status": "DISMISSED"})
    assert dismissed.json()["total"] == 1

    high = await client.get(f"{PREFIX}/todos", params={"priority": "HIGH"})
    assert high.json()["total"] == 1

    keyword = await client.get(f"{PREFIX}/todos", params={"q": "忽略"})
    assert keyword.json()["total"] == 1


async def test_completing_recurring_todo_creates_next(client):
    due = date.today()
    created = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(title="周巡检", recurrence="WEEKLY", dueDate=due.isoformat()),
    )
    name = created.json()["name"]
    assert created.json()["autoGenerated"] is False

    completed = await client.put(
        f"{PREFIX}/todos/{name}",
        json=todo_payload(
            title="周巡检",
            recurrence="WEEKLY",
            dueDate=due.isoformat(),
            completed=True,
        ),
    )
    assert completed.status_code == 200
    assert completed.json()["completed"] is True

    items = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(items) == 2
    next_todo = next(item for item in items if item["name"] != name)
    assert next_todo["completed"] is False
    assert next_todo["autoGenerated"] is True
    assert next_todo["dueDate"] == (due + timedelta(weeks=1)).isoformat()


async def test_uncompleting_removes_untouched_generated_todo(client):
    due = date.today()
    created = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(title="周巡检", recurrence="WEEKLY", dueDate=due.isoformat()),
    )
    name = created.json()["name"]
    payload = todo_payload(
        title="周巡检", recurrence="WEEKLY", dueDate=due.isoformat()
    )
    await client.put(f"{PREFIX}/todos/{name}", json={**payload, "completed": True})
    await client.put(f"{PREFIX}/todos/{name}", json={**payload, "completed": False})

    items = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(items) == 1


async def test_uncompleting_removes_generated_todo_after_days(app, client):
    from datetime import datetime, time

    from sqlalchemy import select

    from app.modules.todos.models import Todo

    day_past = date.today() - timedelta(days=2)
    payload = todo_payload(
        title="日巡检", recurrence="DAILY", dueDate=day_past.isoformat()
    )
    created = await client.post(f"{PREFIX}/todos", json=payload)
    name = created.json()["name"]
    done = await client.put(
        f"{PREFIX}/todos/{name}", json={**payload, "completed": True}
    )
    assert done.status_code == 200

    # 模拟隔了几天才取消完成：自动生成的下一条仍是完成当天推算出的下一期
    async with app.state.db.sessionmaker() as session:
        child = await session.scalar(
            select(Todo).where(Todo.auto_generated.is_(True))
        )
        assert child is not None
        child.due_date = (day_past + timedelta(days=1)).isoformat()
        child.created_at = datetime.combine(day_past, time(12, 0)).astimezone()
        await session.commit()

    reopened = await client.put(
        f"{PREFIX}/todos/{name}", json={**payload, "completed": False}
    )
    assert reopened.status_code == 200
    items = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert [item["name"] for item in items] == [name]


async def test_recurring_todo_requires_due_date(client):
    response = await client.post(
        f"{PREFIX}/todos", json=todo_payload(recurrence="DAILY")
    )
    assert response.status_code == 400
    assert "截止日期" in response.json()["error"]["message"]


async def test_agent_todos_must_be_completed(client):
    response = await client.post(
        f"{PREFIX}/todos", json=todo_payload(source="AGENT")
    )
    assert response.status_code == 400
    assert "Agent" in response.json()["error"]["message"]

    ok = await client.post(
        f"{PREFIX}/todos", json=todo_payload(source="AGENT", completed=True)
    )
    assert ok.status_code == 200
    assert ok.json()["source"] == "AGENT"


async def test_completed_and_dismissed_conflict(client):
    response = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(completed=True, dismissed=True),
    )
    assert response.status_code == 400


async def test_delete_todo(client):
    created = await client.post(f"{PREFIX}/todos", json=todo_payload())
    name = created.json()["name"]

    assert (await client.delete(f"{PREFIX}/todos/{name}", params={"confirm": "true"})).status_code == 204
    assert (await client.get(f"{PREFIX}/todos/{name}")).status_code == 404

# ---------------------------------------------------------------- test_notes.py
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

# ---------------------------------------------------------------- test_commands.py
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
