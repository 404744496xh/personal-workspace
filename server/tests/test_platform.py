import base64
import hashlib
import io
import json
import zipfile
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.models import Note, Project, ProjectGitHistory, QuickCommand, Skill, Todo
from app.modules.changes.service import append_change
from app.modules.reports import service as report
from tests.helpers import PREFIX, note_payload, project_payload

# ---------------------------------------------------------------- test_settings.py
PAGE_API = "/workspace/api"


async def test_settings_defaults(client):
    response = await client.get(f"{PAGE_API}/settings")
    assert response.status_code == 200
    body = response.json()
    assert body["collapseShortcut"] == "z+d+v"
    assert body["searchShortcut"] == "s+s"
    assert body["prevNavShortcut"] == "["
    assert body["nextNavShortcut"] == "]"
    assert body["autoWeeklyDay"] == 5
    assert body["autoWeeklyTime"] == "18:00"
    assert body["weekTemplate"].startswith("## 一、本周工作总结")


async def test_settings_save_normalizes(client):
    payload = {
        "collapseShortcut": "a+b",
        "quickTodoShortcut": "",
        "searchShortcut": "ctrl+k",
        "prevNavShortcut": "alt+arrowup",
        "nextNavShortcut": "",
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
    assert body["prevNavShortcut"] == "alt+arrowup"
    assert body["nextNavShortcut"] == "]"
    assert body["aiBaseUrl"] == "https://api.example.com/v1"
    assert body["autoWeeklyDay"] == 5
    assert body["autoWeeklyTime"] == "18:00"
    # 和插件一致：存空串，读取时才回落到默认模板
    assert body["weekTemplate"] == ""

    reloaded = await client.get(f"{PAGE_API}/settings")
    assert reloaded.json()["reportOwnerName"] == "张三"
    assert reloaded.json()["weekTemplate"].startswith("## 一、本周工作总结")


async def test_settings_too_long(client):
    response = await client.put(
        f"{PAGE_API}/settings", json={"aiBaseUrl": "x" * 501}
    )
    assert response.status_code == 400
    assert "设置项过长" in response.json()["error"]["message"]


async def test_settings_legacy_single_model_becomes_one_entry(client):
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiBaseUrl": "https://api.example.com/v1",
            "aiModel": "model-a",
            "aiApiKey": "key-a",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert [item["id"] for item in body["aiModels"]] == ["legacy"]
    assert body["currentModelId"] == "legacy"
    assert body["aiModels"][0]["model"] == "model-a"

    loaded = (await client.get(f"{PAGE_API}/settings")).json()
    assert len(loaded["aiModels"]) == 1
    assert loaded["currentModelId"] == "legacy"
    assert loaded["aiBaseUrl"] == "https://api.example.com/v1"


async def test_settings_multiple_models_and_current_switch(client):
    payload = {
        "aiModels": [
            {
                "id": "model-1",
                "name": "DeepSeek",
                "baseUrl": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "apiKey": "key-1",
            },
            {
                "id": "model-2",
                "name": "本地",
                "baseUrl": "http://127.0.0.1:11434/v1",
                "model": "qwen",
                "apiKey": "",
            },
        ],
        "currentModelId": "model-2",
    }
    saved = await client.put(f"{PAGE_API}/settings", json=payload)
    assert saved.status_code == 200
    body = saved.json()
    assert body["currentModelId"] == "model-2"
    # 旧字段镜像当前模型
    assert body["aiBaseUrl"] == "http://127.0.0.1:11434/v1"
    assert body["aiModel"] == "qwen"
    assert body["aiApiKey"] == ""

    switched = await client.put(
        f"{PAGE_API}/settings",
        json={**payload, "currentModelId": "model-1"},
    )
    assert switched.json()["currentModelId"] == "model-1"
    assert switched.json()["aiModel"] == "deepseek-chat"
    assert switched.json()["aiApiKey"] == "key-1"


async def test_settings_invalid_current_falls_back_and_clear(client):
    models = [
        {"id": "a", "name": "A", "baseUrl": "https://a/v1", "model": "a", "apiKey": "ka"},
        {"id": "b", "name": "B", "baseUrl": "https://b/v1", "model": "b", "apiKey": "kb"},
    ]
    fallback = await client.put(
        f"{PAGE_API}/settings",
        json={"aiModels": models, "currentModelId": "missing"},
    )
    assert fallback.json()["currentModelId"] == "a"

    cleared = await client.put(f"{PAGE_API}/settings", json={"aiModels": []})
    body = cleared.json()
    assert body["aiModels"] == []
    assert body["currentModelId"] == ""
    assert body["aiBaseUrl"] == ""
    assert body["aiModel"] == ""
    assert body["aiApiKey"] == ""


async def test_settings_current_ai_model_helper():
    from app.modules.settings.schemas import AiModelConfig, defaults
    from app.modules.settings.service import current_ai_model

    settings = defaults()
    assert current_ai_model(settings) is None
    settings.ai_models = [
        AiModelConfig(id="a", name="A", base_url="https://a/v1", model="a"),
        AiModelConfig(id="b", name="B", base_url="https://b/v1", model="b"),
    ]
    settings.current_model_id = "b"
    assert current_ai_model(settings).id == "b"
    assert current_ai_model(settings, "a").id == "a"
    assert current_ai_model(settings, "missing") is None


async def test_settings_feature_models_roundtrip_and_cleanup(client):
    models = [
        {"id": "a", "name": "A", "baseUrl": "https://a/v1", "model": "a", "apiKey": "ka"},
        {"id": "b", "name": "B", "baseUrl": "https://b/v1", "model": "b", "apiKey": "kb"},
    ]
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiModels": models,
            "currentModelId": "a",
            "aiFeatureModels": {
                "report": "b",
                "wiki": "missing",
                "note_edit": "",
                "unknown": "a",
            },
        },
    )
    assert saved.status_code == 200
    assert saved.json()["aiFeatureModels"] == {"report": "b"}

    loaded = (await client.get(f"{PAGE_API}/settings")).json()
    assert loaded["aiFeatureModels"] == {"report": "b"}

    # 删除被引用的模型后分配自动失效
    cleared = await client.put(
        f"{PAGE_API}/settings",
        json={"aiModels": [models[0]], "currentModelId": "a", "aiFeatureModels": {"report": "b"}},
    )
    assert cleared.json()["aiFeatureModels"] == {}


async def test_settings_feature_ai_model_helper():
    from app.modules.settings.schemas import AiModelConfig, defaults
    from app.modules.settings.service import feature_ai_model

    settings = defaults()
    settings.ai_models = [
        AiModelConfig(id="a", name="A", base_url="https://a/v1", model="a"),
        AiModelConfig(id="b", name="B", base_url="https://b/v1", model="b"),
    ]
    settings.current_model_id = "a"
    settings.ai_feature_models = {"report": "b", "wiki": "missing"}
    assert feature_ai_model(settings, "report").id == "b"
    assert feature_ai_model(settings, "wiki") is None
    assert feature_ai_model(settings, "api_chat") is None


async def test_report_uses_feature_model_and_explicit_override(client, monkeypatch):
    from app.core.ai import AiClient

    models = [
        {"id": "a", "name": "A", "baseUrl": "https://a/v1", "model": "model-a", "apiKey": "ka"},
        {"id": "b", "name": "B", "baseUrl": "https://b/v1", "model": "model-b", "apiKey": "kb"},
        {"id": "c", "name": "C", "baseUrl": "https://c/v1", "model": "model-c", "apiKey": "kc"},
    ]
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiModels": models,
            "currentModelId": "a",
            "aiFeatureModels": {"report": "b"},
        },
    )
    assert saved.status_code == 200

    seen: list[str] = []

    async def fake_chat(self, messages, *, temperature=0):
        seen.append(self.model)
        return "# 周报\n内容"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    payload = {"view": "week", "start": "2026-12-07", "end": "2026-12-13"}
    response = await client.post(f"{PAGE_API}/report", json=payload)
    assert response.status_code == 200
    assert seen == ["model-b"]

    overridden = await client.post(
        f"{PAGE_API}/report", json={**payload, "modelId": "c"}
    )
    assert overridden.status_code == 200
    assert seen[-1] == "model-c"


async def test_notes_features_use_feature_models(client, monkeypatch):
    from app.core.ai import AiClient

    models = [
        {"id": "a", "name": "A", "baseUrl": "https://a/v1", "model": "model-a", "apiKey": "ka"},
        {"id": "b", "name": "B", "baseUrl": "https://b/v1", "model": "model-b", "apiKey": "kb"},
        {"id": "c", "name": "C", "baseUrl": "https://c/v1", "model": "model-c", "apiKey": "kc"},
    ]
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiModels": models,
            "currentModelId": "a",
            "aiFeatureModels": {"note_summary": "b", "todo_import": "c"},
        },
    )
    assert saved.status_code == 200

    seen: list[str] = []

    async def fake_chat(self, messages, *, temperature=0):
        seen.append(self.model)
        return "[]"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    summary = await client.post(
        f"{PAGE_API}/note-summary", json={"title": "文档", "content": "正文"}
    )
    assert summary.status_code == 200
    assert seen[-1] == "model-b"

    imported = await client.post(
        f"{PAGE_API}/ai-import", json={"text": "一件事"}
    )
    assert imported.status_code == 200
    assert seen[-1] == "model-c"


async def test_api_ai_chat_uses_feature_model(client, monkeypatch):
    from app.core.ai import AiClient

    models = [
        {"id": "a", "name": "A", "baseUrl": "https://a/v1", "model": "model-a", "apiKey": "ka"},
        {"id": "b", "name": "B", "baseUrl": "https://b/v1", "model": "model-b", "apiKey": "kb"},
    ]
    saved = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiModels": models,
            "currentModelId": "a",
            "aiFeatureModels": {"api_chat": "b"},
        },
    )
    assert saved.status_code == 200

    seen: dict[str, str] = {}

    async def fake_chat(self, messages, *, temperature=0):
        seen["model"] = self.model
        seen["baseUrl"] = self.base_url
        return "好的"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json={"messages": [{"role": "user", "content": "解释一下"}]},
    )
    assert response.status_code == 200
    assert seen == {"model": "model-b", "baseUrl": "https://b/v1"}


async def test_report_rejects_unknown_model(client):
    response = await client.post(
        f"{PAGE_API}/report-v6",
        json={
            "view": "month",
            "start": "2026-12-01",
            "end": "2026-12-31",
            "modelId": "missing",
        },
    )
    assert response.status_code == 400
    assert "模型不存在" in response.json()["error"]["message"]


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
    from app.modules.reports import service as report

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
    await client.post(
        f"{PREFIX}/diagrams",
        json={"title": "架构图", "project": project["name"]},
    )
    await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [git_commit()]},
    )
    await client.put(
        f"{PREFIX}/projects/{project['name']}/wiki/overview",
        json={
            "title": "总览",
            "html": "<html><body>wiki</body></html>",
            "kind": "overview",
            "revision": "abc123",
        },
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
        assert manifest["counts"]["wiki"] == 1
        lines = archive.read("data.ndjson").decode().strip().splitlines()
    assert len(lines) == 7  # 项目、待办、文档、图、Git 历史、架构页、设置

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
        "apiRequests": 0,
        "notes": 1,
        "diagrams": 1,
        "skills": 0,
        "projectAgents": 0,
        "projectGit": 1,
        "wiki": 1,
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
    wiki = (await client.get(f"{PREFIX}/projects/{projects[0]['name']}/wiki")).json()
    assert [page["slug"] for page in wiki] == ["overview"]


async def test_backup_rewrites_absolute_attachment_url(client):
    payload = b"png-bytes"
    digest = hashlib.sha256(payload).hexdigest()
    manifest = {
        "format": "personal-workspace-backup",
        "version": "2",
        "exportedAt": "2026-12-01T00:00:00Z",
        "baseUrl": "https://old.example.com",
        "counts": {"projects": 0, "todos": 0, "commands": 0, "notes": 1,
                   "skills": 0, "projectAgents": 0, "projectGit": 0},
        "attachments": [
            {
                "path": f"attachments/{digest}",
                "url": "/uploads/pic.png",
                "filename": "pic.png",
                "mediaType": "image/png",
                "size": len(payload),
                "sha256": digest,
            }
        ],
        "warnings": [],
    }
    note_entry = {
        "type": "note",
        "data": {
            "title": "带图文档",
            "content": "![x](https://old.example.com/uploads/pic.png)",
            "tags": [],
            "todos": [],
        },
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr("data.ndjson", json.dumps(note_entry, ensure_ascii=False))
        archive.writestr(f"attachments/{digest}", payload)

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", buffer.getvalue(), "application/zip")},
    )
    assert imported.status_code == 200
    notes = (await client.get(f"{PREFIX}/notes")).json()
    detail = (await client.get(f"{PREFIX}/notes/{notes[0]['name']}")).json()
    assert "old.example.com" not in detail["content"]
    assert "/uploads/" in detail["content"]


async def test_backup_keeps_recurring_series(client):
    # seriesId 不在 API 契约里，但备份必须保留，否则导入后循环任务不再续期
    created = (
        await client.post(
            f"{PREFIX}/todos",
            json={
                "title": "循环任务",
                "priority": "MEDIUM",
                "recurrence": "WEEKLY",
                "dueDate": "2026-12-01",
            },
        )
    ).json()
    assert created["recurrence"] == "WEEKLY"

    export = await client.get(f"{PREFIX}/backup")
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        lines = archive.read("data.ndjson").decode().strip().splitlines()
    todo_entry = next(
        json.loads(line) for line in lines if json.loads(line)["type"] == "todo"
    )
    assert todo_entry["data"]["seriesId"]

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200

    todos = (await client.get(f"{PREFIX}/todos")).json()["items"]
    assert len(todos) == 1
    todo = todos[0]
    done = await client.put(
        f"{PREFIX}/todos/{todo['name']}",
        json={
            "title": todo["title"],
            "priority": todo["priority"],
            "recurrence": "WEEKLY",
            "dueDate": "2026-12-01",
            "completed": True,
        },
    )
    assert done.status_code == 200

    after = (await client.get(f"{PREFIX}/todos?size=50")).json()["items"]
    assert len(after) == 2, "完成循环任务后应生成下一期"
    # 已过期的中间周期会跳过，下一期只保证在原到期日之后
    assert any(
        item["dueDate"] and item["dueDate"] > "2026-12-01" and not item["completed"]
        for item in after
    )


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
    assert got.json()["commits"][0]["body"] == ""

    with_body = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={
            "commits": [
                git_commit(
                    hash="f" * 40,
                    subject="feat: 带正文",
                    body="第一行说明\n第二行说明",
                )
            ]
        },
    )
    assert with_body.status_code == 200
    detail = await client.get(
        f"{PREFIX}/projects/{project['name']}/git/{'f' * 40}"
    )
    assert detail.status_code == 200
    assert detail.json()["body"] == "第一行说明\n第二行说明"
    missing = await client.get(
        f"{PREFIX}/projects/{project['name']}/git/{'0' * 40}"
    )
    assert missing.status_code == 404

    tolerant = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={
            "commits": [
                git_commit(hash="c" * 40, authoredAt="", subject="x" * 600)
            ]
        },
    )
    assert tolerant.status_code == 200
    tolerant_commit = tolerant.json()["commits"][0]
    assert tolerant_commit["authoredAt"] == ""
    assert len(tolerant_commit["subject"]) == 500

    invalid = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [git_commit(hash="not-a-hash")]},
    )
    assert invalid.status_code == 400
    assert "hash" in invalid.json()["error"]["message"]

    assert (
        await client.delete(f"{PREFIX}/projects/{project['name']}/git", params={"confirm": "true"})
    ).status_code == 204
    assert (
        await client.get(f"{PREFIX}/projects/{project['name']}/git")
    ).json()["commits"] == []


def test_todo_line_is_compact_for_week_and_detailed_for_year():
    todo = Todo(
        name="t1",
        owner="tester",
        title="实现随机卷按题型配额抽题",
        detail="按考生 id 播种，发布时冻结快照",
        priority="HIGH",
        project="p1",
        module="考试",
        reporter="张三",
        due_date="2026-12-31",
        completed=False,
        dismissed=False,
        pinned=False,
        recurrence="NONE",
        source="USER",
    )
    titles = {"p1": "项目一"}
    assert report._todo_line(todo, titles) == "- [项目一 / 考试] 实现随机卷按题型配额抽题"
    detailed = report._todo_line(todo, titles, detailed=True)
    assert "详情：" in detailed
    assert "截止 2026-12-31" in detailed
    assert "提出人 张三" in detailed
    assert "高优先级" in detailed
    # 没有项目时归入未分类
    todo.project = None
    assert report._todo_line(todo, titles) == "- [未分类] 实现随机卷按题型配额抽题"


async def test_git_commit_validation_matches_plugin(client):
    project = (await client.post(f"{PREFIX}/projects", json=project_payload())).json()
    url = f"{PREFIX}/projects/{project['name']}/git"

    # 没有时区的提交时间直接拒绝
    naive = await client.put(
        url,
        json={"commits": [{"hash": "a" * 40, "subject": "x", "authoredAt": "2026-12-01T10:00:00"}]},
    )
    assert naive.status_code == 400

    saved = await client.put(
        url,
        json={
            "commits": [
                {
                    "hash": "a" * 40,
                    "subject": "  标题  ",
                    "authoredAt": "2026-12-01T10:00:00+08:00",
                    "refs": ["  main  ", "main", "", "dev"],
                }
            ]
        },
    )
    assert saved.status_code == 200
    commit = saved.json()["commits"][0]
    assert commit["subject"] == "标题"
    assert commit["refs"] == ["main", "dev"]

    # commits 必填，省略不会清空历史
    missing = await client.put(url, json={})
    assert missing.status_code == 400


def test_report_defaults_avoid_todo_dumps():
    from app.modules.reports.defaults import REQUIREMENTS, WEEK_TEMPLATE, YEAR_TEMPLATE

    assert "不逐条列待办" in WEEK_TEMPLATE
    assert "2000-4000 字" in YEAR_TEMPLATE
    # 周报面向领导，不写内部统计数字和技术实现细节
    assert "不写具体统计数字" in REQUIREMENTS
    assert "不写具体统计数字" in report.BASE_SYSTEM_PROMPT
    assert "进度：XX%" not in report.BASE_SYSTEM_PROMPT
    assert "等 N 项" not in WEEK_TEMPLATE
    assert "不写事项 / 需求数量" in WEEK_TEMPLATE
    assert "不罗列或补充完成的功能点" in WEEK_TEMPLATE
    assert "不逐项罗列完成的功能点" in report.BASE_SYSTEM_PROMPT
    # 按研发周报写法：结果/影响表达、计划与实际一致、风险不得省略或误标状态
    assert "对象 + 动作 + 结果/影响" in WEEK_TEMPLATE
    assert "未完成计划或存在未解决风险不能标绿" in WEEK_TEMPLATE
    assert "有未解决风险或阻塞时状态不能标绿" in report.BASE_SYSTEM_PROMPT
    assert "风险与阻塞必须如实上报" in report.BASE_SYSTEM_PROMPT


def test_report_prompt_includes_git_commits():
    project = Project(
        name="p1",
        owner="tester",
        title="纳诺培训系统",
        modules=[],
        status="DEV",
        status_history=[],
        note=None,
        environments=[],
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
    assert "不写待办条数" in prompt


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
    assert url.startswith("/attachments/")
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
            environments=[],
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

            from app.modules.auth.models import User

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


async def test_admin_endpoint_catalog(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "catalogadmin", "password": "secret12345"},
        )
        response = await admin.get("/admin/api/endpoints")
        assert response.status_code == 200
        groups = response.json()["groups"]
        by_key = {group["key"]: group for group in groups}
        assert by_key["projects"]["label"] == "项目"
        project_items = {
            (item["method"], item["path"], item["label"], tuple(item["pathParams"]))
            for item in by_key["projects"]["items"]
        }
        assert ("GET", f"{PREFIX}/projects", "项目列表", ()) in project_items
        create_project = next(
            item
            for item in by_key["projects"]["items"]
            if item["method"] == "POST" and item["path"] == f"{PREFIX}/projects"
        )
        assert create_project["bodyKind"] == "json"
        template = json.loads(create_project["bodyTemplate"])
        # 模型提供了 json_schema_extra 示例时，接口调试模板直接使用示例（比占位「示例」更可用）
        assert template["title"] == "培训系统"
        assert "modules" in template
        delete_project = next(
            item
            for item in by_key["projects"]["items"]
            if item["method"] == "DELETE" and item["path"] == f"{PREFIX}/projects/{{name}}"
        )
        assert delete_project["suggestedQuery"] == "confirm=true"
        assert any(param["name"] == "confirm" for param in delete_project["queryParams"])
        raw_wiki = next(
            item
            for item in by_key["wiki"]["items"]
            if item["path"] == f"{PREFIX}/projects/{{project}}/wiki/{{slug}}/raw"
        )
        assert raw_wiki["pathParams"] == ["project", "slug"]
        import_backup = next(
            item
            for item in by_key["backup"]["items"]
            if item["method"] == "POST" and item["path"] == f"{PREFIX}/backup"
        )
        assert import_backup["bodyKind"] == "multipart"
        assert import_backup["fileFields"] == ["file"]

        catalog = set()
        for group in groups:
            assert group["label"]
            for item in group["items"]:
                assert item["path"].startswith((f"{PREFIX}/", "/workspace/api/"))
                assert item["label"]
                catalog.add((item["method"], item["path"]))

        expected = {
            (method.upper(), path)
            for path, operations in app.openapi()["paths"].items()
            if path.startswith((f"{PREFIX}/", "/workspace/api/"))
            for method in operations
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}
        }
        assert catalog == expected

        async with _client(app) as visitor:
            await visitor.post(
                f"{PREFIX}/auth/register",
                json={"username": "catalogplain", "password": "secret12345"},
            )
            assert (await visitor.get("/admin/api/endpoints")).status_code == 403


async def test_admin_call_multipart_upload(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "uploadadmin", "password": "secret12345"},
        )
        payload = base64.b64encode(b"fake-png-bytes").decode()
        response = await admin.post(
            "/admin/api/call",
            json={
                "method": "POST",
                "path": f"{PREFIX}/images",
                "files": [
                    {"field": "file", "filename": "pixel.png", "contentBase64": payload}
                ],
            },
        )
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == 200
        url = json.loads(result["body"])["url"]
        assert url.startswith("/attachments/")
        attachments = Path(app.state.settings.data_dir) / "attachments"
        assert any(item.is_file() for item in attachments.rglob("*"))

        bad = await admin.post(
            "/admin/api/call",
            json={
                "method": "POST",
                "path": f"{PREFIX}/images",
                "files": [
                    {"field": "file", "filename": "x.png", "contentBase64": "%%%"}
                ],
            },
        )
        assert bad.status_code == 400


async def test_admin_logs_filters_and_export(client):
    from app.core import audit as audit_service

    audit_service.clear()
    audit_service.record(
        method="GET",
        path=f"{PREFIX}/projects",
        query="q=test",
        status=200,
        duration_ms=40,
        username="alice",
        ip="127.0.0.1",
        user_agent="normal-agent",
    )
    audit_service.record(
        method="POST",
        path=f"{PREFIX}/projects",
        query="",
        status=500,
        duration_ms=1200,
        username="bob",
        ip="127.0.0.1",
        user_agent="slow-agent",
    )

    slow = await client.get(
        "/admin/api/logs", params={"minDurationMs": 500, "path": f"{PREFIX}/projects"}
    )
    assert slow.status_code == 200
    slow_items = slow.json()["items"]
    assert len(slow_items) == 1
    assert slow_items[0]["duration_ms"] == 1200

    errors = await client.get(
        "/admin/api/logs", params={"status": "error", "path": f"{PREFIX}/projects"}
    )
    assert {item["status"] for item in errors.json()["items"]} == {500}

    exported_json = await client.get(
        "/admin/api/logs/export",
        params={"format": "json", "path": f"{PREFIX}/projects"},
    )
    assert exported_json.status_code == 200
    assert "attachment;" in exported_json.headers["content-disposition"]
    assert len(exported_json.json()) == 2

    exported_csv = await client.get(
        "/admin/api/logs/export",
        params={"format": "csv", "path": f"{PREFIX}/projects", "minDurationMs": 500},
    )
    assert exported_csv.status_code == 200
    assert exported_csv.text.startswith("\ufefftime,method,path")
    assert "slow-agent" in exported_csv.text
    assert "normal-agent" not in exported_csv.text

    bad = await client.get("/admin/api/logs/export", params={"format": "xml"})
    assert bad.status_code == 400


async def test_admin_logs_survive_restart(app):
    from app.core import audit as audit_service
    from app.main import create_app

    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "logadmin", "password": "secret12345"},
        )
        audit_service.clear()
        audit_service.record(
            method="GET",
            path=f"{PREFIX}/projects",
            query="persist=1",
            status=200,
            duration_ms=33,
            username="alice",
            ip="127.0.0.1",
            user_agent="persisted-agent",
        )
        log_file = Path(app.state.settings.data_dir) / "logs" / "request-logs.jsonl"
        assert log_file.is_file()

        # 模拟进程重启：同一个数据目录重新创建应用，应重新加载落盘的调用日志
        restarted = create_app(app.state.settings)
        await restarted.state.db.dispose()
        body = (
            await admin.get("/admin/api/logs", params={"path": f"{PREFIX}/projects"})
        ).json()
    items = [item for item in body["items"] if item["user_agent"] == "persisted-agent"]
    assert len(items) == 1
    assert items[0]["query"] == "persist=1"
    assert items[0]["duration_ms"] == 33
    assert items[0]["username"] == "alice"


async def test_admin_system_status_and_registration_toggle(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "sysadmin", "password": "secret12345"},
        )
        status = await admin.get("/admin/api/status")
        assert status.status_code == 200
        body = status.json()
        assert body["status"] == "ok"
        assert body["version"] == "0.1.0"
        assert body["database"]["connected"] is True
        assert body["database"]["backend"] == "sqlite"
        assert body["dataDir"]["diskTotalBytes"] > 0
        assert body["scheduler"]["enabled"] is False
        assert body["scheduler"]["running"] is False
        assert body["registrationEnabled"] is True

        closed = await admin.put(
            "/admin/api/system/settings", json={"registrationEnabled": False}
        )
        assert closed.status_code == 200
        assert closed.json()["registrationEnabled"] is False
        settings = (await admin.get("/admin/api/system/settings")).json()
        assert settings["registrationEnabled"] is False
        assert settings["envDefault"] is True

        async with _client(app) as guest:
            denied = await guest.post(
                f"{PREFIX}/auth/register",
                json={"username": "newbie", "password": "secret12345"},
            )
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "REGISTRATION_CLOSED"
            assert (await guest.get("/register")).status_code == 403
            assert "注册一个" not in (await guest.get("/login")).text

        opened = await admin.put(
            "/admin/api/system/settings", json={"registrationEnabled": True}
        )
        assert opened.status_code == 200
        async with _client(app) as guest:
            registered = await guest.post(
                f"{PREFIX}/auth/register",
                json={"username": "newbie", "password": "secret12345"},
            )
            assert registered.status_code == 200
            assert registered.json()["role"] == "member"

        audit = (await admin.get("/admin/api/audit?category=admin")).json()
        changes = [
            item
            for item in audit["items"]
            if item["action"] == "system.registration"
        ]
        assert [item["detail"]["enabled"] for item in changes] == [True, False]


async def test_admin_user_safety_controls_and_audit(app):
    async with _client(app) as admin:
        await admin.post(
            f"{PREFIX}/auth/register",
            json={"username": "safetyadmin", "password": "secret12345"},
        )
        created = await admin.post(
            "/admin/api/users",
            json={"username": "worker", "password": "workerpass1", "role": "member"},
        )
        assert created.status_code == 200
        user_id = created.json()["id"]

        async with _client(app) as worker:
            assert (
                await worker.post(
                    f"{PREFIX}/auth/login",
                    json={"username": "worker", "password": "workerpass1"},
                )
            ).status_code == 200
            assert (await worker.get(f"{PREFIX}/auth/me")).status_code == 200
            token_response = await worker.post(
                f"{PREFIX}/auth/tokens", json={"name": "cli"}
            )
            assert token_response.status_code == 200
            token = token_response.json()["token"]

            rows = (await admin.get("/admin/api/users")).json()
            worker_row = next(row for row in rows if row["username"] == "worker")
            assert worker_row["apiTokenCount"] == 1
            assert worker_row["sessionCount"] >= 1
            assert worker_row["lastActiveAt"] is not None

            assert (
                await admin.post(f"/admin/api/users/{user_id}/force-logout")
            ).status_code == 204
            assert (await worker.get(f"{PREFIX}/auth/me")).status_code == 401

        cli_headers = {"Authorization": f"Bearer {token}"}
        async with _client(app, headers=cli_headers) as cli:
            assert (await cli.get(f"{PREFIX}/projects")).status_code == 200
            revoked = await admin.post(f"/admin/api/users/{user_id}/revoke-tokens")
            assert revoked.status_code == 200
            assert revoked.json()["revoked"] == 1
            assert (await cli.get(f"{PREFIX}/projects")).status_code == 401

        admin_row = next(
            row for row in (await admin.get("/admin/api/users")).json()
            if row["username"] == "safetyadmin"
        )
        assert (
            await admin.post(f"/admin/api/users/{admin_row['id']}/force-logout")
        ).status_code == 400

        async with _client(app) as guest:
            bad = await guest.post(
                f"{PREFIX}/auth/login",
                json={"username": "worker", "password": "wrongpass1"},
            )
            assert bad.status_code == 401

        admin_audit = (await admin.get("/admin/api/audit?category=admin")).json()
        actions = {item["action"] for item in admin_audit["items"]}
        assert {"user.create", "user.force_logout", "user.revoke_tokens"} <= actions
        assert admin_audit["stats"]["adminOps"] >= 3

        login_audit = (await admin.get("/admin/api/audit", params={"category": "login", "minutes": 1440})).json()
        assert login_audit["stats"]["loginFailures"] >= 1
        assert any(
            item["action"] == "login.failed" and item["target"] == "worker"
            for item in login_audit["items"]
        )


async def test_openapi_documentation(app):
    schema = app.openapi()
    assert "认证" in schema["info"]["description"]
    assert "错误结构" in schema["info"]["description"]

    tags = {item["name"]: item.get("description") for item in schema.get("tags", [])}
    assert tags["todos"] and tags["apis"] and tags["admin"]
    assert {"ErrorResponse", "ErrorDetail"} <= set(schema["components"]["schemas"])
    assert {"BearerAuth", "SessionCookie"} <= set(schema["components"]["securitySchemes"])

    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation.get("summary"), f"{method} {path} 缺少 summary"
            assert operation.get("description"), f"{method} {path} 缺少 description"
            assert operation["summary"].isascii() is False, f"{method} {path} summary 应为中文"
            for tag in operation.get("tags", []):
                assert tags.get(tag), f"标签 {tag} 缺少说明"
            responses = operation["responses"]
            assert "422" not in responses, f"{method} {path} 不应暴露默认 422"
            if path.startswith(("/api/v1/", "/workspace/api/", "/admin/api/")) and (
                operation.get("parameters") or operation.get("requestBody")
            ):
                assert "400" in responses, f"{method} {path} 缺少统一 400"
                assert responses["400"]["content"]["application/json"]["schema"] == {
                    "$ref": "#/components/schemas/ErrorResponse"
                }

    protected = schema["paths"]["/api/v1/todos"]["get"]
    assert protected["security"] == [{"BearerAuth": []}, {"SessionCookie": []}]
    assert "401" in protected["responses"]
    assert schema["paths"]["/api/v1/auth/login"]["post"]["security"] == []
    assert "403" in schema["paths"]["/admin/api/users"]["get"]["responses"]

    todo_schema = schema["components"]["schemas"]["TodoUpsertRequest"]
    assert todo_schema["properties"]["title"]["description"]
    assert todo_schema["example"]["title"] == "完成考试详情页"
    todo_params = {
        param["name"]: param for param in protected["parameters"]
    }
    assert todo_params["status"]["description"]
