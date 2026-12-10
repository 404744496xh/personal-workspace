from datetime import date, timedelta

from tests.helpers import PREFIX, project_payload, todo_payload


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
    assert body["source"] == "USER"
    assert body["createdAt"].endswith("Z")


async def test_module_must_belong_to_project(client):
    project = await create_project(client, modules=["后端"])
    response = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(project=project["name"], module="不存在"),
    )
    assert response.status_code == 400
    assert "标签" in response.json()["error"]["message"]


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

    assert (await client.delete(f"{PREFIX}/todos/{name}")).status_code == 204
    assert (await client.get(f"{PREFIX}/todos/{name}")).status_code == 404
