from datetime import datetime
from pathlib import Path

from app.modules.jobs import runner as job_runner
from app.modules.jobs import scheduler
from tests.helpers import PREFIX, todo_payload

PAGE_API = "/workspace/api"


async def _drain_jobs(app) -> None:
    # 一次 --once 只处理一个任务；连续跑两次确保当前队列清空
    await job_runner.worker_loop(app.state.db, once=True)
    await job_runner.worker_loop(app.state.db, once=True)


async def _enable_auto_backup(client, time="03:00", keep=7):
    response = await client.put(
        f"{PAGE_API}/settings",
        json={
            "autoBackupEnabled": True,
            "autoBackupTime": time,
            "autoBackupKeep": keep,
        },
    )
    assert response.status_code == 200
    return response.json()


async def test_backup_snapshot_create_list_download_delete(client):
    await client.post(
        f"{PREFIX}/projects",
        json={"title": "项目A", "modules": [], "status": "DEV"},
    )
    first = await client.post(f"{PREFIX}/backup/snapshots")
    assert first.status_code == 200
    body = first.json()
    assert body["kind"] == "MANUAL"
    assert body["size"] > 0
    assert body["counts"]["projects"] == 1
    assert body["createdAt"].endswith("Z")

    second = await client.post(f"{PREFIX}/backup/snapshots")
    assert second.status_code == 200
    assert second.json()["name"] != body["name"]

    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert [item["name"] for item in listed] == [second.json()["name"], body["name"]]

    download = await client.get(f"{PREFIX}/backup/snapshots/{body['name']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    assert "attachment; filename=" in download.headers["content-disposition"]
    assert download.content[:2] == b"PK"

    assert (await client.delete(f"{PREFIX}/backup/snapshots/{body['name']}")).status_code == 400
    assert (
        await client.delete(f"{PREFIX}/backup/snapshots/{body['name']}", params={"confirm": "true"})
    ).status_code == 204
    remaining = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert [item["name"] for item in remaining] == [second.json()["name"]]


async def test_backup_snapshot_owner_isolation(client, app):
    created = (await client.post(f"{PREFIX}/backup/snapshots")).json()
    from app.core.errors import ApiError
    from app.modules.backup import service as backup

    async with app.state.db.sessionmaker() as session:
        try:
            await backup.get_snapshot(session, "other", created["name"])
            raise AssertionError("expected 404")
        except ApiError as error:
            assert error.status_code == 404


async def test_backup_restore_replace_and_backup_first(client):
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="旧待办"))
    snapshot = (await client.post(f"{PREFIX}/backup/snapshots")).json()

    await client.post(f"{PREFIX}/todos", json=todo_payload(title="新待办"))
    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(todos) == 2

    restored = await client.post(
        f"{PREFIX}/backup/snapshots/{snapshot['name']}/restore",
        params={"replace": "true"},
    )
    assert restored.status_code == 200
    assert restored.json()["todos"] == 1

    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert [item["title"] for item in todos] == ["旧待办"]

    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    kinds = [item["kind"] for item in listed]
    assert kinds.count("PRE_RESTORE") == 1
    assert kinds.count("MANUAL") == 1


async def test_backup_restore_merge_keeps_existing(client):
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="旧待办"))
    snapshot = (await client.post(f"{PREFIX}/backup/snapshots")).json()

    await client.post(f"{PREFIX}/todos", json=todo_payload(title="新待办"))
    restored = await client.post(
        f"{PREFIX}/backup/snapshots/{snapshot['name']}/restore",
        params={"replace": "false", "backupFirst": "false"},
    )
    assert restored.status_code == 200
    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    # 合并导入不按标题去重：原有旧待办、新待办和快照里导入的旧待办都在
    assert sorted(item["title"] for item in todos) == ["新待办", "旧待办", "旧待办"]
    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert [item["name"] for item in listed] == [snapshot["name"]]


async def test_auto_backup_prune_only_removes_auto(client, app):
    from app.modules.backup import service as backup

    manual = (await client.post(f"{PREFIX}/backup/snapshots")).json()
    storage = app.state.storage
    async with app.state.db.sessionmaker() as session:
        for _ in range(3):
            await backup.create_snapshot(session, "tester", storage, "AUTO")
        await backup.create_snapshot(session, "tester", storage, "PRE_RESTORE")
        removed = await backup.prune_auto_snapshots(session, "tester", storage, 2)
        assert removed == 1
        rows = await backup.list_snapshots(session, "tester")

    kinds = [row.kind for row in rows]
    assert kinds.count("AUTO") == 2
    assert kinds.count("MANUAL") == 1
    assert kinds.count("PRE_RESTORE") == 1
    assert any(row.name == manual["name"] for row in rows)


async def test_scheduler_auto_backup_once_per_day(client, app, tmp_path):
    data_dir = Path(app.state.settings.data_dir)
    await _enable_auto_backup(client, time="03:00", keep=2)
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="待办"))
    manual = (await client.post(f"{PREFIX}/backup/snapshots")).json()

    async def autos():
        return [
            item
            for item in (await client.get(f"{PREFIX}/backup/snapshots")).json()
            if item["kind"] == "AUTO"
        ]

    # 未到点不执行
    await scheduler.tick(app.state.db, data_dir, datetime(2026, 12, 15, 2, 59))
    await _drain_jobs(app)
    assert await autos() == []

    # 到点入队并执行一次
    await scheduler.tick(app.state.db, data_dir, datetime(2026, 12, 15, 3, 5))
    await _drain_jobs(app)
    first = await autos()
    assert len(first) == 1

    # 当天再次 tick 不重复入队，也不重复执行
    await scheduler.tick(app.state.db, data_dir, datetime(2026, 12, 15, 9, 0))
    await _drain_jobs(app)
    assert len(await autos()) == 1

    # 第二天到点再生成，保留 2 份自动备份，手动备份不动
    await scheduler.tick(app.state.db, data_dir, datetime(2026, 12, 16, 3, 0))
    await _drain_jobs(app)
    await scheduler.tick(app.state.db, data_dir, datetime(2026, 12, 17, 3, 0))
    await _drain_jobs(app)
    autos_list = await autos()
    assert len(autos_list) == 2
    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert any(item["name"] == manual["name"] for item in listed)


async def test_auto_backup_settings_normalized(client):
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={"autoBackupEnabled": True, "autoBackupTime": "25:70", "autoBackupKeep": 999},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["autoBackupEnabled"] is True
    assert body["autoBackupTime"] == "03:00"
    assert body["autoBackupKeep"] == 7


async def test_direct_replace_import_creates_pre_restore_snapshot(client):
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="旧待办"))
    exported = await client.get(f"{PREFIX}/backup")
    assert exported.status_code == 200
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="新待办"))
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", exported.content, "application/zip")},
    )
    assert imported.status_code == 200
    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert [item["title"] for item in todos] == ["旧待办"]
    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert [item["kind"] for item in listed] == ["PRE_RESTORE"]


async def test_replace_import_failure_restores_pre_restore_snapshot(app, client):
    import io
    import json
    import zipfile

    import pytest
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

    from app.modules.backup import service as backup_service
    from app.modules.todos.models import Todo

    project = await client.post(f"{PREFIX}/projects", json={"title": "项目"})
    name = project.json()["name"]
    await client.put(f"{PREFIX}/projects/{name}/agents", json={"content": "# 说明"})
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="旧待办"))
    exported = await client.get(f"{PREFIX}/backup")
    assert exported.status_code == 200
    await client.post(f"{PREFIX}/todos", json=todo_payload(title="新待办"))

    # 构造一个能通过前置校验、但在写入阶段失败（重复 AGENTS）的坏备份
    source = zipfile.ZipFile(io.BytesIO(exported.content))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "manifest.json":
                manifest = json.loads(data)
                manifest["counts"]["projectAgents"] = (
                    int(manifest["counts"].get("projectAgents") or 0) + 1
                )
                data = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
            elif info.filename == "data.ndjson":
                lines = [line for line in data.decode("utf-8").splitlines() if line.strip()]
                agents = next(
                    line for line in lines if json.loads(line).get("type") == "agents"
                )
                lines.append(agents)
                data = ("\n".join(lines) + "\n").encode("utf-8")
            archive.writestr(info, data)
    malformed = buffer.getvalue()

    async with app.state.db.sessionmaker() as session:
        with pytest.raises(IntegrityError):
            await backup_service.import_zip(
                session,
                "tester",
                malformed,
                True,
                app.state.storage,
                app.state.attachment_store,
            )
    async with app.state.db.sessionmaker() as session:
        titles = sorted(
            (await session.scalars(select(Todo.title))).all()
        )
        assert titles == ["新待办", "旧待办"]
    listed = (await client.get(f"{PREFIX}/backup/snapshots")).json()
    assert [item["kind"] for item in listed] == ["PRE_RESTORE"]


def test_import_project_tags_maps_legacy_report_excluded():
    from app.modules.backup.service import _import_project_tags

    assert _import_project_tags({"tags": [], "reportExcluded": False}) == ["工作"]
    assert _import_project_tags({"tags": [], "reportExcluded": True}) == ["个人"]
    assert _import_project_tags({"tags": ["学习"], "reportExcluded": True}) == ["学习"]
    assert _import_project_tags({"tags": ["工作", "学习"], "reportExcluded": False}) == [
        "工作",
        "学习",
    ]
    assert _import_project_tags({"tags": ["工作"]}) == ["工作"]
