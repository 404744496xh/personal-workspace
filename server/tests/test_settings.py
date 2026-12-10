PAGE_API = "/workspace/api"


async def test_settings_defaults(client):
    response = await client.get(f"{PAGE_API}/settings")
    assert response.status_code == 200
    body = response.json()
    assert body["collapseShortcut"] == "z+d+v"
    assert body["searchShortcut"] == "s+s"
    assert body["autoWeeklyDay"] == 5
    assert body["autoWeeklyTime"] == "18:00"
    assert body["weekTemplate"].startswith("## 一、本周工作总结")


async def test_settings_save_normalizes(client):
    payload = {
        "collapseShortcut": "a+b",
        "quickTodoShortcut": "",
        "searchShortcut": "ctrl+k",
        "aiBaseUrl": " https://api.example.com/v1 ",
        "aiModel": "model",
        "aiApiKey": "key",
        "reportOwnerName": "张三",
        "reportGroupName": "",
        "reportRequirements": "",
        "weekTemplate": "",
        "monthTemplate": "",
        "yearTemplate": "",
        "autoWeeklyEnabled": True,
        "autoWeeklyDay": 9,
        "autoWeeklyTime": "25:00",
        "autoMonthlyEnabled": False,
        "autoMonthlyDay": 0,
        "autoMonthlyTime": "09:30",
        "autoYearlyEnabled": False,
        "autoYearlyMonth": 12,
        "autoYearlyDay": 31,
        "autoYearlyTime": "18:00",
    }
    saved = await client.put(f"{PAGE_API}/settings", json=payload)
    assert saved.status_code == 200
    body = saved.json()
    assert body["collapseShortcut"] == "a+b"
    assert body["quickTodoShortcut"] == "n+t"
    assert body["aiBaseUrl"] == "https://api.example.com/v1"
    assert body["autoWeeklyDay"] == 5
    assert body["autoWeeklyTime"] == "18:00"
    assert body["weekTemplate"].startswith("## 一、本周工作总结")

    reloaded = await client.get(f"{PAGE_API}/settings")
    assert reloaded.json()["reportOwnerName"] == "张三"


async def test_settings_too_long(client):
    response = await client.put(
        f"{PAGE_API}/settings", json={"aiBaseUrl": "x" * 501}
    )
    assert response.status_code == 400
    assert "设置项过长" in response.json()["error"]["message"]


async def test_report_defaults(client):
    response = await client.get(f"{PAGE_API}/report-defaults")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"requirements", "weekTemplate", "monthTemplate", "yearTemplate"}


async def test_note_templates_roundtrip(client):
    empty = await client.get(f"{PAGE_API}/note-templates")
    assert empty.json() == {"templates": None}

    saved = await client.put(
        f"{PAGE_API}/note-templates",
        json={"templates": [{"name": "周会", "content": "## 议题"}]},
    )
    assert saved.status_code == 200
    assert saved.json()["templates"] == [{"name": "周会", "content": "## 议题"}]

    duplicated = await client.put(
        f"{PAGE_API}/note-templates",
        json={
            "templates": [
                {"name": "周会", "content": "a"},
                {"name": "周会", "content": "b"},
            ]
        },
    )
    assert duplicated.status_code == 400
    assert "不能重复" in duplicated.json()["error"]["message"]
