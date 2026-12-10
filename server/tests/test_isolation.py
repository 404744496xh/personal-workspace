"""跨用户隔离测试。

当前服务是单用户令牌，身份固定；这里直接往库里写另一个 owner 的数据，
验证所有读写路径都按 owner 过滤，不会串数据。
"""

from app.models import Note, Project, QuickCommand, Skill, Todo
from app.services.changes import append_change
from tests.helpers import PREFIX, project_payload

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
    import io
    import json
    import zipfile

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
        from sqlalchemy import select

        remaining = (
            await session.scalars(select(Project).where(Project.owner == OTHER))
        ).all()
    assert len(remaining) == 1
