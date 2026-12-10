from tests.helpers import PREFIX, note_payload, project_payload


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
