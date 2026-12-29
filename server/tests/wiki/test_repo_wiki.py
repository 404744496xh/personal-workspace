"""服务端架构生成：证据过滤与 archify 候选组装。"""

from pathlib import Path

import pytest

from app.core.errors import ApiError
from app.modules.wiki import repo_wiki
from app.modules.wiki.repo_scan import RepoSnapshot
from tests.helpers import PREFIX, project_payload


def make_snapshot(tmp_path: Path) -> RepoSnapshot:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("line1\nline2\nline3\n", encoding="utf-8")
    (root / "main.py").write_text("x\ny\n", encoding="utf-8")
    return RepoSnapshot(
        root=root,
        revision="a" * 40,
        files=["app.py", "main.py"],
        excerpts={
            "app.py": "    1| line1\n    2| line2\n    3| line3",
            "main.py": "    1| x\n    2| y",
        },
    )


def architecture_spec() -> repo_wiki.PageSpec:
    return repo_wiki.PageSpec(
        slug="overview",
        title="总览",
        kind="overview",
        diagram_type="architecture",
        module=None,
        instruction="画总览",
        files={},
    )


def arch_spec() -> repo_wiki.PageSpec:
    return repo_wiki.PageSpec(
        slug="overview",
        title="总览",
        kind="overview",
        diagram_type="architecture",
        module=None,
        instruction="画架构",
        files={},
    )


def test_build_architecture_layers(tmp_path):
    snapshot = make_snapshot(tmp_path)
    graph = {
        "entry": [{"id": "gateway", "label": "网关", "sublabel": "入口"}],
        "modules": [
            {
                "id": "api",
                "label": "服务端",
                "sublabel": "处理请求",
                "sources": [{"path": "app.py", "line": 2, "endLine": 99}],
            },
            {
                "id": "db-module",
                "label": "数据访问",
                "sources": [{"path": "missing.py", "line": 1}],
            },
        ],
        "storage": [{"id": "db", "label": "数据库", "type": "database"}],
        "connections": [
            {"from": "gateway", "to": "api", "label": "HTTP"},
            {"from": "api", "to": "db", "label": "SQL"},
            {"from": "api", "to": "db-module", "label": "模块内调用"},
            {"from": "api", "to": "ghost", "label": "无效"},
        ],
        "cards": [{"dot": "rose", "title": "风险", "items": ["没有重试"]}],
    }

    payload = repo_wiki.build_architecture(arch_spec(), graph, snapshot, evidence=True)

    assert payload["diagram_type"] == "architecture"
    assert payload["meta"]["quality_profile"] == "showcase"
    assert payload["meta"]["viewBox"][0] >= 1100
    nodes = {item["label"]: item for item in payload["components"]}
    for node in payload["components"]:
        assert len(node["pos"]) == 2
        assert len(node["size"]) == 2
    assert nodes["服务端"]["sources"][0]["end_line"] == 3
    assert "sources" not in nodes["数据访问"]
    # 只保留相邻层连线：网关→服务端、服务端→数据库
    assert {(item["from"], item["to"]) for item in payload["connections"]} == {
        ("gateway", "api"),
        ("api", "db"),
    }
    titles = [item["title"] for item in payload["cards"]]
    assert "未入图的依赖" in titles


def test_build_architecture_without_evidence_adds_files_card(tmp_path):
    snapshot = make_snapshot(tmp_path)
    graph = {
        "entry": [{"id": "gateway", "label": "网关"}],
        "modules": [
            {
                "id": "api",
                "label": "服务端",
                "sources": [{"path": "app.py", "line": 1, "endLine": 2}],
            }
        ],
        "storage": [{"id": "db", "label": "数据库"}],
        "connections": [
            {"from": "gateway", "to": "api", "label": "HTTP"},
            {"from": "api", "to": "db", "label": "SQL"},
        ],
    }

    payload = repo_wiki.build_architecture(arch_spec(), graph, snapshot, evidence=False)

    assert all("sources" not in node for node in payload["components"])
    assert payload["cards"][0]["title"] == "关键文件"
    assert payload["cards"][0]["items"] == ["app.py"]


def test_build_workflow_steps(tmp_path):
    snapshot = make_snapshot(tmp_path)
    spec = repo_wiki.PageSpec(
        slug="flow-1",
        title="申请流程",
        kind="flow",
        diagram_type="workflow",
        module=None,
        instruction="",
        files={},
    )
    graph = {
        "lanes": [{"id": "user", "label": "员工"}, {"id": "system", "label": "系统"}],
        "steps": [
            {"id": "apply", "lane": "user", "label": "提交申请", "type": "frontend"},
            {"id": "check", "lane": "system", "label": "校验名额"},
            {"id": "notify", "lane": "system", "label": "发送通知", "type": "messagebus"},
        ],
        "edges": [
            {"from": "apply", "to": "check", "label": "提交"},
            {"from": "check", "to": "notify", "label": "通过"},
        ],
        "cards": [{"dot": "amber", "title": "异常", "items": ["名额满进候补"]}],
    }

    payload = repo_wiki.build_workflow(spec, graph, snapshot, evidence=False)

    assert payload["diagram_type"] == "workflow"
    assert [node["col"] for node in payload["nodes"]] == [0, 1, 2]
    assert {node["lane"] for node in payload["nodes"]} == {"user", "system"}
    assert all(edge["role"] == "main" for edge in payload["edges"])
    assert payload["cards"][0]["title"] == "异常"


def test_build_lifecycle_main_path(tmp_path):
    snapshot = make_snapshot(tmp_path)
    spec = repo_wiki.PageSpec(
        slug="state-1",
        title="计划状态",
        kind="state",
        diagram_type="lifecycle",
        module=None,
        instruction="",
        files={},
    )
    graph = {
        "mainPath": ["草稿", "已发布", "已截止"],
        "states": [
            {"name": "草稿", "type": "start", "note": "管理员创建"},
            {"name": "已发布", "type": "active"},
            {"name": "已截止", "type": "success"},
            {"name": "已取消", "type": "failure"},
        ],
        "transitions": [
            {"from": "草稿", "to": "已发布", "label": "发布"},
            {"from": "已发布", "to": "已截止", "label": "到截止时间"},
            {"from": "已发布", "to": "已取消", "label": "取消"},
        ],
    }

    payload = repo_wiki.build_lifecycle(spec, graph, snapshot, evidence=False)

    assert payload["diagram_type"] == "lifecycle"
    assert len(payload["mainPath"]) == 3
    ids = {state["id"] for state in payload["states"]}
    assert set(payload["mainPath"]) <= ids
    assert len(payload["transitions"]) == 3
    assert all("note" not in state for state in payload["states"])
    assert payload["states"][0]["sublabel"] == "管理员创建"


def test_auto_fix_lifecycle_moves_sublabels_to_card():
    payload = {
        "diagram_type": "lifecycle",
        "meta": {"title": "状态：调研发布状态"},
        "mainPath": ["state-0", "state-1"],
        "states": [
            {"id": "state-0", "type": "start", "label": "草稿", "sublabel": "管理员创建调研"},
            {"id": "state-1", "type": "success", "label": "已发布"},
        ],
        "transitions": [{"from": "state-0", "to": "state-1", "label": "发布"}],
    }
    error = (
        '{"error": "Lifecycle layout validation failed:\\n- The lifecycle is 1460px wide; '
        'at 9px text it stays readable on a desktop only up to 1395px.",'
        ' "diagnostics": [{"code": "lifecycle/too-wide"}]}'
    )

    assert repo_wiki._auto_fix(payload, error) is True
    assert all("sublabel" not in state for state in payload["states"])
    assert payload["cards"] == [
        {"dot": "slate", "title": "状态说明", "items": ["草稿：管理员创建调研"]}
    ]
    assert repo_wiki._auto_fix(payload, error) is False


async def test_render_skips_repair_after_last_attempt(tmp_path, monkeypatch):
    snapshot = make_snapshot(tmp_path)
    spec = repo_wiki.PageSpec(
        slug="state-1",
        title="状态",
        kind="state",
        diagram_type="lifecycle",
        module=None,
        instruction="",
        files={},
    )
    graph = {
        "states": [
            {"name": "草稿", "type": "start"},
            {"name": "已完成", "type": "success"},
        ],
        "transitions": [{"from": "草稿", "to": "已完成", "label": "提交"}],
    }
    repairs: list[dict] = []

    async def fake_repair(_client, _system, candidate, _errors):
        repairs.append(candidate)
        return candidate

    monkeypatch.setattr(
        repo_wiki, "_run_archify", lambda *_args, **_kwargs: (1, '{"error": "forced failure"}')
    )
    monkeypatch.setattr(repo_wiki, "_repair", fake_repair)
    workdir = tmp_path / "work"
    workdir.mkdir()

    with pytest.raises(ApiError) as error:
        await repo_wiki._render(
            None, spec, "", graph, snapshot, workdir, None, False
        )
    assert error.value.code == "ARCHIFY_FAILED"
    assert len(repairs) == 2


def test_markdown_to_html_basics():
    source = (
        "# 标题"
        + chr(10) + chr(10)
        + "> 摘要"
        + chr(10) + chr(10)
        + "## 职责"
        + chr(10) + chr(10)
        + "- **入口**：`GET /x`"
        + chr(10)
        + "- 存储"
        + chr(10) + chr(10)
        + "```py"
        + chr(10)
        + "print(1)"
        + chr(10)
        + "```"
    )
    html = repo_wiki.markdown_to_html(source)
    assert "<h1>标题</h1>" in html
    assert "<blockquote>摘要</blockquote>" in html
    assert "<h2>职责</h2>" in html
    assert "<li><strong>入口</strong>：<code>GET /x</code></li>" in html
    assert "<pre><code>print(1)</code></pre>" in html
    assert "<script>" not in repo_wiki.markdown_to_html("<script>")


def test_markdown_to_html_table():
    source = (
        "## 通知与定时任务"
        + chr(10) + chr(10)
        + "| 通知事件 | 渠道 | 触发时机 |"
        + chr(10)
        + "| --- | --- | --- |"
        + chr(10)
        + "| 考试发布提醒 | `企微` | 开考前 1 天 |"
        + chr(10)
        + "| 未确认 | 邮件 | 截止时 |"
    )
    html = repo_wiki.markdown_to_html(source)

    assert '<div class="table-wrap"><table>' in html
    assert "<th>通知事件</th><th>渠道</th><th>触发时机</th>" in html
    assert '<td>考试发布提醒</td><td><code>企微</code></td><td>开考前 1 天</td>' in html
    assert "<td>未确认</td><td>邮件</td><td>截止时</td>" in html


def test_build_sequence_filters_and_assigns_y(tmp_path):
    snapshot = make_snapshot(tmp_path)
    spec = repo_wiki.PageSpec(
        slug="flow-1",
        title="流程",
        kind="flow",
        diagram_type="sequence",
        module=None,
        instruction="画流程",
        files={},
    )
    graph = {
        "participants": [
            {"id": "ui", "label": "前端", "type": "frontend"},
            {"id": "api", "label": "服务端", "type": "backend"},
            {"id": "db", "label": "数据库", "type": "database"},
        ],
        "messages": [
            {"from": "ui", "to": "api", "label": "POST /todos", "note": "带 JWT"},
            {"from": "api", "to": "api", "label": "自环"},
            {"from": "api", "to": "db", "label": "INSERT", "variant": "return"},
            {"from": "ghost", "to": "db", "label": "无效"},
        ],
        "segments": [{"label": "写入", "fromMessage": 1, "toMessage": 2}],
    }

    payload = repo_wiki.build_sequence(spec, graph, snapshot, evidence=True)

    assert [item["label"] for item in payload["participants"]] == ["前端", "服务端", "数据库"]
    assert len(payload["messages"]) == 2
    assert payload["messages"][0]["y"] == 180
    assert payload["messages"][1]["y"] == 244
    assert payload["messages"][1]["variant"] == "return"
    assert payload["messages"][0]["note"] == "带 JWT"
    assert payload["segments"][0]["label"] == "写入"
    assert payload["activations"]


def repo_payload(local_path: str | None) -> dict:
    payload = {
        "id": "repo-1",
        "name": "代码",
        "platform": "other",
        "url": None,
        "branch": "main",
    }
    if local_path:
        payload["localPath"] = local_path
    return payload


async def test_generate_requires_local_repo(client, tmp_path):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="无路径", repos=[repo_payload(None)]),
        )
    ).json()

    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/wiki/generate", json={}
    )
    assert response.status_code == 400
    assert "本地仓库" in response.json()["error"]["message"]


async def test_generate_requires_ai_config(client, tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("print(1)\n", encoding="utf-8")
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="有路径", repos=[repo_payload(str(root))]),
        )
    ).json()

    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/wiki/generate", json={}
    )
    assert response.status_code == 503
    assert "AI" in response.json()["error"]["message"]


class FakeAi:
    configured = True

    async def chat(self, messages, temperature=0):  # noqa: ARG002
        return "{}"


async def test_generate_pipeline_saves_pages(client, app, tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("print(1)\nprint(2)\n", encoding="utf-8")
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="流水线", repos=[repo_payload(str(root))]),
        )
    ).json()

    captured: dict[str, str] = {}

    async def fake_inventory(_client, _snapshot, workspace_context=""):
        captured["workspace"] = workspace_context
        return {
            "stack": "Python",
            "domains": [
                {
                    "name": "任务管理",
                    "paths": ["app.py"],
                    "responsibility": "管理任务",
                    "entrypoints": ["GET /todos"],
                }
            ],
            "flows": [{"name": "创建任务", "steps": ["打开页面", "提交", "落库"]}],
            "stateMachines": [],
        }

    async def fake_render(_client, spec, _system, _graph, _snapshot, _workdir, _repo_root, _evidence):
        return "<html><body>ok</body></html>", {"meta": {"title": spec.title}}

    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    monkeypatch.setattr(repo_wiki, "_render", fake_render)

    database = app.state.db
    async with database.sessionmaker() as session:
        results = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work",
        )

    assert [item["status"] for item in results] == ["done"] * 4
    assert "项目说明" in captured["workspace"]
    pages = (await client.get(f"{PREFIX}/projects/{project['name']}/wiki")).json()
    assert {page["slug"] for page in pages} == {
        "overview",
        "doc-overview",
        "doc-domain-1",
        "flow-1",
    }


def test_plan_keeps_all_core_domain_flows_and_states(tmp_path):
    snapshot = make_snapshot(tmp_path)
    inventory = {
        "domains": [{"name": "考试", "paths": ["app.py"]}],
        "flows": [
            {"name": f"流程{i}", "domain": "考试", "steps": ["发布"]} for i in range(1, 9)
        ],
        "stateMachines": [
            {"name": f"对象{i}状态", "domain": "考试"} for i in range(1, 9)
        ],
    }

    pages = repo_wiki._plan(inventory, snapshot)
    slugs = {page.slug for page in pages}

    assert {"flow-8", "state-8"} <= slugs
    flow8 = next(page for page in pages if page.slug == "flow-8")
    assert "业务参与人" in flow8.instruction
    state8 = next(page for page in pages if page.slug == "state-8")
    assert "参与人动作" in state8.instruction


def test_plan_uses_inventory_domain_names_over_stale_known_domains(tmp_path):
    snapshot = make_snapshot(tmp_path)
    inventory = {
        "domains": [
            {"name": "培训计划", "paths": ["app.py"], "links": ["面授场次(FacetoFace)"]},
            {"name": "在线课程", "paths": ["app.py"]},
        ],
        "flows": [
            {
                "name": "培训计划整体流程",
                "scope": "overall",
                "domain": "培训计划与实施",
                "steps": ["创建计划", "发布"],
            },
            {
                "name": "在线课程学习流程",
                "scope": "overall",
                "domain": "在线课程",
                "steps": ["上架课程", "员工学习"],
            },
            {
                "name": "面授报名签到流程",
                "scope": "variant",
                "domain": "培训计划与实施",
                "steps": ["报名", "签到"],
            },
        ],
        "stateMachines": [{"name": "培训计划状态", "domain": "培训计划与实施"}],
    }

    pages = repo_wiki._plan(inventory, snapshot, known_domains=["培训计划与实施", "课程学习"])
    doc = next(page for page in pages if page.slug == "doc-domain-1")
    flow1 = next(page for page in pages if page.slug == "flow-1")
    flow3 = next(page for page in pages if page.slug == "flow-3")
    state1 = next(page for page in pages if page.slug == "state-1")

    assert doc.module == "培训计划"
    assert flow1.module == doc.module
    assert flow3.module == doc.module
    assert state1.module == doc.module
    assert "整体流程" in flow1.instruction
    assert "变体补充流程" in flow3.instruction
    assert "培训计划整体流程" in doc.instruction


def test_plan_keeps_all_flows_without_fixed_limit(tmp_path):
    snapshot = make_snapshot(tmp_path)
    inventory = {
        "domains": [{"name": "域", "paths": ["app.py"]}],
        "flows": [
            {"name": f"流程{i}", "domain": "域", "scope": "overall", "steps": ["发布"]}
            for i in range(1, 16)
        ],
        "stateMachines": [
            {"name": f"状态{i}", "domain": "域"} for i in range(1, 13)
        ],
    }

    pages = repo_wiki._plan(inventory, snapshot)
    slugs = {page.slug for page in pages}

    assert {"flow-15", "state-12"} <= slugs


def test_doc_html_includes_toc_from_second_level_headings():
    source = (
        "# 标题"
        + chr(10) + chr(10)
        + "> 摘要"
        + chr(10) + chr(10)
        + "## 功能与角色"
        + chr(10) + chr(10)
        + "- 角色"
        + chr(10) + chr(10)
        + "## 业务规则"
        + chr(10) + chr(10)
        + "- 规则"
    )
    html = repo_wiki.doc_html("标题", source)

    assert 'class="wiki-outline"' in html
    assert 'data-outline-expand' in html
    assert 'class="wiki-outline-flyout"' in html
    assert 'class="wiki-outline-card"' in html
    assert 'data-target="sec-1"' in html and 'data-target="sec-2"' in html
    assert '<h2 id="sec-1">功能与角色</h2>' in html
    assert 'href="#sec-1"' not in html


async def test_inventory_prompt_includes_source_excerpts(tmp_path):
    snapshot = make_snapshot(tmp_path)
    captured: list[list[dict[str, str]]] = []

    class CaptureAi:
        async def chat(self, messages, temperature=0):  # noqa: ARG002
            captured.append(messages)
            return "{}"

    await repo_wiki._inventory(CaptureAi(), snapshot)

    prompt = captured[0][1]["content"]
    assert "关键文件源码" in prompt
    assert "line1" in prompt


async def test_inventory_prompt_includes_symbol_outline(tmp_path):
    snapshot = make_snapshot(tmp_path)
    snapshot.outlines = {"app.py": "L7 class QYSViewSet(viewsets.ModelViewSet):"}
    captured: list[list[dict[str, str]]] = []

    class CaptureAi:
        async def chat(self, messages, temperature=0):  # noqa: ARG002
            captured.append(messages)
            return "{}"

    await repo_wiki._inventory(CaptureAi(), snapshot)

    prompt = captured[0][1]["content"]
    assert "文件结构摘要" in prompt
    assert "QYSViewSet" in prompt


async def test_inventory_and_page_prompts_include_workspace_context(tmp_path):
    snapshot = make_snapshot(tmp_path)
    captured: list[list[dict[str, str]]] = []

    class CaptureAi:
        async def chat(self, messages, temperature=0):  # noqa: ARG002
            captured.append(messages)
            return "{}"

    await repo_wiki._inventory(CaptureAi(), snapshot, "业务规则：取消订单会回滚库存")

    prompt = captured[0][1]["content"]
    assert "业务规则：取消订单会回滚库存" in prompt
    page_prompt = repo_wiki._page_user_prompt(
        architecture_spec(), {"domains": []}, snapshot, "业务规则：取消订单会回滚库存"
    )
    assert "业务规则：取消订单会回滚库存" in page_prompt


async def test_project_workspace_context_ignores_notes(app):
    from app.modules.notes.models import Note
    from app.modules.projects.models import Project

    async with app.state.db.sessionmaker() as session:
        project = Project(
            name="p1",
            owner="tester",
            title="培训系统",
            modules=["培训"],
            tags=["标签"],
            note="项目背景说明",
        )
        session.add(project)
        session.add(
            Note(
                name="n1",
                owner="tester",
                title="业务规则与状态流转",
                content="取消订单会回滚库存",
                project="p1",
            )
        )
        await session.commit()

        text = await repo_wiki._project_workspace_context(session, "tester", project)

    assert "项目背景说明" in text
    assert "培训" in text
    assert "取消订单会回滚库存" not in text
