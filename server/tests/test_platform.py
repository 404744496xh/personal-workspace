import io
import json
import zipfile
from datetime import date

from sqlalchemy import select

from app.models import Note, Project, ProjectGitHistory, QuickCommand, Skill, Todo
from app.services import report
from app.services.changes import append_change
from tests.helpers import PREFIX, note_payload, project_payload

# ---------------------------------------------------------------- test_settings.py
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


async def test_settings_auto_report_todo_roundtrip(client):
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "autoWeeklyTodo": "todo-week",
            "autoMonthlyTodo": "todo-month",
            "autoYearlyTodo": "",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["autoWeeklyTodo"] == "todo-week"
    assert body["autoMonthlyTodo"] == "todo-month"
    assert body["autoYearlyTodo"] == ""

    reloaded = (await client.get(f"{PAGE_API}/settings")).json()
    assert reloaded["autoWeeklyTodo"] == "todo-week"
    assert reloaded["autoMonthlyTodo"] == "todo-month"


async def test_report_todo_prefers_configured_todo(app):
    from app.models import Todo
    from app.services import report

    async with app.state.db.sessionmaker() as session:
        session.add(
            Todo(
                name="todo-year",
                owner="tester",
                title="年终总结",
                detail="",
                priority="LOW",
            )
        )
        session.add(
            Todo(
                name="todo-custom",
                owner="tester",
                title="年度复盘",
                detail="",
                priority="LOW",
            )
        )
        await session.commit()

        # 设置里选定的待办优先，即使标题不是内置的同名候选
        assert (
            await report._report_todo_name(session, "tester", "year", "todo-custom")
            == "todo-custom"
        )
        # 选定的待办不存在时退回同名匹配
        assert (
            await report._report_todo_name(session, "tester", "year", "missing")
            == "todo-year"
        )
        # 留空沿用同名匹配
        assert await report._report_todo_name(session, "tester", "year", "") == "todo-year"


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

# ---------------------------------------------------------------- test_backup.py
async def test_backup_roundtrip(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    await client.post(
        f"{PREFIX}/todos",
        json={"title": "任务", "priority": "LOW", "project": project["name"]},
    )
    await client.post(f"{PREFIX}/notes", json=note_payload(project=project["name"]))
    await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [git_commit()]},
    )

    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200
    assert export.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == "personal-workspace-backup"
        assert manifest["version"] == "2"
        assert manifest["counts"]["projects"] == 1
        assert manifest["counts"]["todos"] == 1
        assert manifest["counts"]["projectGit"] == 1
        lines = archive.read("data.ndjson").decode().strip().splitlines()
    assert len(lines) == 5  # 项目、待办、文档、Git 历史、设置

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200
    assert imported.json() == {
        "todos": 1,
        "projects": 1,
        "commands": 0,
        "notes": 1,
        "skills": 0,
        "projectAgents": 0,
        "projectGit": 1,
    }

    # replace 后数据没有被复制成两份
    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert len(projects) == 1
    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(todos) == 1
    # 项目名被重映射，待办仍指向新项目
    assert todos[0]["project"] == projects[0]["name"]
    git = (await client.get(f"{PREFIX}/projects/{projects[0]['name']}/git")).json()
    assert git["commits"][0]["subject"] == "feat: 示例"


def git_commit(**overrides):
    commit = {
        "hash": "a" * 40,
        "parents": [],
        "author": "xiahan",
        "authoredAt": "2026-12-10T10:00:00+08:00",
        "subject": "feat: 示例",
        "refs": ["main"],
    }
    commit.update(overrides)
    return commit


async def test_git_history_import_and_validation(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload(title="Git 项目"))
    ).json()
    older = git_commit(
        hash="b" * 40,
        parents=["a" * 40],
        subject="fix: 旧提交",
        authoredAt="2026-12-09T10:00:00+08:00",
    )
    newer = git_commit()
    saved = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [older, newer, newer]},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert [item["hash"] for item in body["commits"]] == ["a" * 40, "b" * 40]
    assert body["project"] == project["name"]
    assert body["importedAt"].endswith("Z")

    got = await client.get(f"{PREFIX}/projects/{project['name']}/git")
    assert got.status_code == 200
    assert got.json()["commits"][0]["author"] == "xiahan"

    invalid = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [git_commit(hash="not-a-hash")]},
    )
    assert invalid.status_code == 400
    assert "hash" in invalid.json()["error"]["message"]

    assert (
        await client.delete(f"{PREFIX}/projects/{project['name']}/git")
    ).status_code == 204
    assert (
        await client.get(f"{PREFIX}/projects/{project['name']}/git")
    ).json()["commits"] == []


def test_report_prompt_includes_git_commits():
    project = Project(
        name="p1",
        owner="tester",
        title="纳诺培训系统",
        modules=[],
        status="DEV",
        status_history=[],
        note=None,
        links=[],
        tags=[],
        source="USER",
        report_excluded=False,
    )
    history = ProjectGitHistory(
        name="g1",
        owner="tester",
        project="p1",
        commits=[git_commit(subject="feat: 考试筛选")],
    )
    prompt = report.build_prompt(
        "week",
        date(2026, 12, 7),
        date(2026, 12, 13),
        "张三",
        "",
        [],
        [project],
        [],
        [history],
    )
    assert "本周期代码提交（1）" in prompt
    assert "feat: 考试筛选" in prompt
    assert "代码提交 1 次" in prompt


async def test_backup_rejects_unknown_zip(client):
    response = await client.post(
        f"{PREFIX}/backup",
        files={"file": ("bad.zip", b"not a zip", "application/zip")},
    )
    assert response.status_code == 400


async def test_image_upload(client):
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    response = await client.post(
        f"{PREFIX}/images",
        files={"file": ("dot.png", payload, "image/png")},
    )
    assert response.status_code == 200
    url = response.json()["url"]
    assert url.startswith("/uploads/")
    served = await client.get(url)
    assert served.status_code == 200
    assert served.content == payload


async def test_image_rejects_non_image(client):
    response = await client.post(
        f"{PREFIX}/images",
        files={"file": ("a.txt", b"text", "text/plain")},
    )
    assert response.status_code == 400

# ---------------------------------------------------------------- test_isolation.py
"""跨用户隔离测试。

当前服务是单用户令牌，身份固定；这里直接往库里写另一个 owner 的数据，
验证所有读写路径都按 owner 过滤，不会串数据。
"""


OTHER = "other-user"


async def seed_other_user(app):
    async with app.state.db.sessionmaker() as session:
        project = Project(
            name="other-project",
            owner=OTHER,
            title="别人的项目",
            modules=[],
            status="DEV",
            status_history=[{"status": "DEV", "startedAt": "2026-12-01T00:00:00Z"}],
            links=[],
            tags=[],
        )
        session.add(project)
        session.add(
            Todo(
                name="other-todo",
                owner=OTHER,
                title="别人的待办",
                detail="",
                priority="HIGH",
                project="other-project",
            )
        )
        session.add(
            Note(
                name="other-note",
                owner=OTHER,
                title="别人的文档",
                content="secret",
                tags=[],
                todos=[],
            )
        )
        session.add(
            QuickCommand(
                name="other-command",
                owner=OTHER,
                title="别人的命令",
                command="echo secret",
                tags=[],
            )
        )
        session.add(
            Skill(
                name="other-skill",
                owner=OTHER,
                title="别人的技能",
                slug="other-skill",
                content="# secret",
                projects=[],
                tags=[],
                files=[],
            )
        )
        await session.commit()
        await append_change(session, OTHER, "todo", "other-todo", payload={"title": "x"})


async def test_lists_only_show_own_data(app, client):
    await seed_other_user(app)

    assert (await client.get(f"{PREFIX}/projects")).json() == []
    assert (await client.get(f"{PREFIX}/todos")).json()["items"] == []
    assert (await client.get(f"{PREFIX}/notes")).json() == []
    assert (await client.get(f"{PREFIX}/commands")).json() == []
    assert (await client.get(f"{PREFIX}/skills")).json() == []
    assert (await client.get(f"{PREFIX}/changes")).json()["changes"] == []
    assert (await client.get(f"{PREFIX}/search", params={"q": "别人"})).json()["hits"] == []

    # 自己的数据不受影响
    await client.post(f"{PREFIX}/projects", json=project_payload())
    assert len((await client.get(f"{PREFIX}/projects")).json()) == 1


async def test_cannot_read_or_mutate_other_users_records(client):
    for kind, name in (
        ("todos", "other-todo"),
        ("notes", "other-note"),
        ("commands", "other-command"),
        ("skills", "other-skill"),
    ):
        assert (await client.get(f"{PREFIX}/{kind}/{name}")).status_code == 404, kind

    # 项目没有单条 GET，用更新和删除验证归属校验
    assert (
        await client.put(
            f"{PREFIX}/projects/other-project", json=project_payload()
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"{PREFIX}/projects/other-project", params={"confirm": "true"}
        )
    ).status_code == 404

    payload = {"title": "篡改", "priority": "LOW"}
    assert (
        await client.put(f"{PREFIX}/todos/other-todo", json=payload)
    ).status_code == 404
    assert (
        await client.delete(f"{PREFIX}/todos/other-todo", params={"confirm": "true"})
    ).status_code == 404
    assert (
        await client.get(f"{PREFIX}/projects/other-project/agents")
    ).status_code == 404


async def test_backup_excludes_other_users(app, client):
    await seed_other_user(app)

    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200

    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        text = archive.read("data.ndjson").decode()
    for key in ("projects", "todos", "notes", "commands", "skills"):
        assert manifest["counts"][key] == 0, key
    assert "other-project" not in text
    assert "other-todo" not in text


async def test_replace_import_does_not_touch_other_users(app, client):
    await seed_other_user(app)
    # 生成一个只含自己数据的备份包
    export = await client.get(f"{PREFIX}/backup")
    await client.post(f"{PREFIX}/projects", json=project_payload())
    await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )

    async with app.state.db.sessionmaker() as session:

        remaining = (
            await session.scalars(select(Project).where(Project.owner == OTHER))
        ).all()
    assert len(remaining) == 1


# ---------------------------------------------------------------- 管理后台

def _client(app, **kwargs):
    from httpx import ASGITransport, AsyncClient

    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", **kwargs
    )


async def test_admin_requires_admin_role(app):
    async with _client(app) as admin:
        # 先注册管理员，再注册一个普通成员
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "bossuser", "password": "secret12345"},
        )
        assert (await admin.get("/admin/api/users")).status_code == 200

        async with _client(app) as visitor:
            await visitor.post(
                f"{PREFIX}/auth/register",
                json={"username": "plainuser", "password": "secret12345"},
            )
            assert (await visitor.get("/admin/api/users")).status_code == 403


async def test_admin_user_management(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "rootuser", "password": "secret12345"},
        )
        created = await admin.post(
            "/admin/api/users",
            json={"username": "worker", "password": "workerpass1", "role": "member"},
        )
        assert created.status_code == 200
        user_id = created.json()["id"]

        rows = (await admin.get("/admin/api/users")).json()
        assert {row["username"] for row in rows} == {"rootuser", "worker"}

        # 重置密码后旧密码失效
        assert (
            await admin.post(
                f"/admin/api/users/{user_id}/reset-password",
                json={"password": "newpass2026"},
            )
        ).status_code == 204
        async with _client(app) as worker:
            assert (
                await worker.post(
                    f"{PREFIX}/auth/login",
                    json={"username": "worker", "password": "workerpass1"},
                )
            ).status_code == 401
            assert (
                await worker.post(
                    f"{PREFIX}/auth/login",
                    json={"username": "worker", "password": "newpass2026"},
                )
            ).status_code == 200

        # 停用后无法登录
        await admin.patch(f"/admin/api/users/{user_id}", json={"disabled": True})
        async with _client(app) as worker:
            disabled_login = await worker.post(
                f"{PREFIX}/auth/login",
                json={"username": "worker", "password": "newpass2026"},
            )
            assert disabled_login.status_code == 403
            assert disabled_login.json()["error"]["code"] == "ACCOUNT_DISABLED"

        # 不能停用自己
        me = (await admin.get(f"{PREFIX}/auth/me")).json()
        async with app.state.db.sessionmaker() as session:
            from sqlalchemy import select

            from app.models.user import User

            root = await session.scalar(select(User).where(User.username == "rootuser"))
        assert me["role"] == "admin"
        assert (
            await admin.patch(
                f"/admin/api/users/{root.id}", json={"disabled": True}
            )
        ).status_code == 400


async def test_admin_logs_and_call(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "logadmin", "password": "secret12345"},
        )
        await admin.post(f"{PREFIX}/projects", json={"title": "日志项目"})

        logs = (await admin.get("/admin/api/logs")).json()
        assert logs["stats"]["total"] >= 1
        assert any(item["path"] == f"{PREFIX}/projects" for item in logs["items"])

        called = await admin.post(
            "/admin/api/call",
            json={"method": "GET", "path": f"{PREFIX}/projects"},
        )
        assert called.status_code == 200
        assert "日志项目" in called.json()["body"]

        blocked = await admin.post(
            "/admin/api/call", json={"method": "GET", "path": "http://example.com"}
        )
        assert blocked.status_code == 400
