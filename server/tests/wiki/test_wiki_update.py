"""项目 Wiki 更新：变更检测、受影响页面映射与增量生成。"""

import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.modules.wiki import repo_wiki
from app.modules.wiki import service as wiki
from app.modules.wiki.repo_wiki import PageSpec
from tests.helpers import PREFIX, project_payload

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="本机没有 git")


def repo_payload(local_path: str) -> dict:
    return {
        "id": "repo-1",
        "name": "代码",
        "platform": "other",
        "url": None,
        "branch": "main",
        "localPath": local_path,
    }


def git_env() -> dict:
    return {
        **os.environ,
        "GIT_AUTHOR_NAME": "tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
        "GIT_AUTHOR_DATE": "2026-12-16T10:00:00+08:00",
        "GIT_COMMITTER_DATE": "2026-12-16T10:00:00+08:00",
    }


def git(repo, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        env=git_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def init_repo(tmp_path) -> tuple:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=git_env())
    file = repo / "app" / "modules" / "todos" / "service.py"
    file.parent.mkdir(parents=True)
    file.write_text("value = 1\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "feat: 初始提交")
    return repo, git(repo, "rev-parse", "HEAD")


def commit_file(repo, relative: str, content: str, message: str) -> str:
    target = repo / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@needs_git
async def test_wiki_status_detects_new_commits(client, tmp_path):
    repo, head1 = init_repo(tmp_path)
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="状态项目", repos=[repo_payload(str(repo))]),
        )
    ).json()
    repo_id = project["repos"][0]["id"]
    base = f"{PREFIX}/projects/{project['name']}/wiki"

    empty = (await client.get(f"{base}/status", params={"repo": repo_id})).json()
    assert empty["stale"] is True
    assert empty["reason"] == "no_pages"
    assert empty["hasPages"] is False
    assert empty["pageCount"] == 0
    assert empty["currentRevision"] == head1[:12]
    assert empty["wikiRevision"] is None

    saved = await client.put(
        f"{base}/overview",
        json={
            "title": "总览",
            "html": "<html></html>",
            "kind": "overview",
            "revision": head1[:12],
            "repo": repo_id,
        },
    )
    assert saved.status_code == 200

    fresh = (await client.get(f"{base}/status", params={"repo": repo_id})).json()
    assert fresh["stale"] is False
    assert fresh["reason"] == "up_to_date"
    assert fresh["hasPages"] is True
    assert fresh["wikiRevision"] == head1[:12]
    assert fresh["changedFiles"] == []

    # 未提交改动只标 dirty，不算进提交差异
    (repo / "app" / "modules" / "todos" / "service.py").write_text(
        "value = 2\n", encoding="utf-8"
    )
    dirty = (await client.get(f"{base}/status", params={"repo": repo_id})).json()
    assert dirty["stale"] is False
    assert dirty["dirty"] is True

    head2 = commit_file(repo, "app/modules/todos/service.py", "value = 3\n", "feat: 更新")
    stale = (await client.get(f"{base}/status", params={"repo": repo_id})).json()
    assert stale["stale"] is True
    assert stale["reason"] == "stale"
    assert stale["dirty"] is False
    assert stale["currentRevision"] == head2[:12]
    assert stale["wikiRevision"] == head1[:12]
    assert stale["changedCount"] == 1
    assert stale["changedFiles"] == ["app/modules/todos/service.py"]


async def test_wiki_status_for_non_git_folder(client, tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "app.py").write_text("print(1)\n", encoding="utf-8")
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="非 Git 项目", repos=[repo_payload(str(folder))]),
        )
    ).json()
    repo_id = project["repos"][0]["id"]
    base = f"{PREFIX}/projects/{project['name']}/wiki"
    await client.put(
        f"{base}/overview",
        json={
            "title": "总览",
            "html": "<html></html>",
            "kind": "overview",
            "revision": "abcdef123456",
            "repo": repo_id,
        },
    )

    status = (await client.get(f"{base}/status", params={"repo": repo_id})).json()
    assert status["stale"] is True
    assert status["reason"] == "not_git"
    assert status["currentRevision"] is None
    assert status["wikiRevision"] == "abcdef123456"


def test_affected_domains_and_page_selection():
    inventory = {
        "domains": [
            {"name": "待办", "paths": ["app/modules/todos"]},
            {"name": "项目", "paths": ["app/modules/projects/"]},
        ],
        "flows": [
            {"name": "创建待办", "domain": "待办"},
            {"name": "项目管理", "domains": ["项目"]},
        ],
        "stateMachines": [
            {"name": "待办状态", "domain": "待办"},
        ],
    }
    affected, unmatched = repo_wiki.affected_domains(
        ["app/modules/todos/service.py", "README.md"], inventory
    )
    assert affected == {"待办"}
    assert unmatched == ["README.md"]

    affected, unmatched = repo_wiki.affected_domains(
        ["app/modules/projects/router.py"], inventory
    )
    assert affected == {"项目"}
    assert unmatched == []

    specs = [
        PageSpec(slug=slug, title=slug, kind=kind, diagram_type="", module=None, instruction="", files={})
        for slug, kind in (
            ("overview", "overview"),
            ("doc-overview", "overview"),
            ("doc-domain-1", "domain"),
            ("doc-domain-2", "domain"),
            ("flow-1", "flow"),
            ("flow-2", "flow"),
            ("state-1", "state"),
            ("doc-ops", "domain"),
        )
    ]
    selected = repo_wiki.select_incremental_pages(specs, inventory, {"待办"})
    assert [spec.slug for spec in selected] == ["doc-domain-1", "flow-1", "state-1"]


class FakeAi:
    configured = True
    timeout = 120

    async def chat(self, messages, temperature=0):  # noqa: ARG002
        return "{}"


INVENTORY = {
    "stack": "Python",
    "domains": [{"name": "待办", "paths": ["app/modules/todos"], "responsibility": "管理待办"}],
    "flows": [{"name": "创建待办", "domain": "待办", "steps": ["打开", "提交"]}],
    "stateMachines": [],
    "notifications": [],
    "jobs": [],
}


@needs_git
async def test_incremental_generate_only_rebuilds_affected_pages(
    client, app, tmp_path, monkeypatch
):
    repo, head1 = init_repo(tmp_path)
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="增量项目", repos=[repo_payload(str(repo))]),
        )
    ).json()
    base = f"{PREFIX}/projects/{project['name']}/wiki"

    inventory_calls = 0
    docs: list[str] = []
    diagrams: list[str] = []

    async def fake_inventory(_client, _snapshot, workspace_context=""):  # noqa: ARG001
        nonlocal inventory_calls
        inventory_calls += 1
        return INVENTORY

    async def fake_render(_client, spec, *_args, **_kwargs):
        diagrams.append(spec.slug)
        return "<html>ok</html>", {"meta": {"title": spec.title}}

    async def fake_render_doc(_client, spec, *_args, **_kwargs):
        docs.append(spec.slug)
        return "<html>doc</html>", "摘要"

    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    monkeypatch.setattr(repo_wiki, "_render", fake_render)
    monkeypatch.setattr(repo_wiki, "_render_doc", fake_render_doc)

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
        state = await wiki.get_state(session, "tester", project["name"], "repo-1")

    assert [item["status"] for item in results] == ["done"] * 4
    assert inventory_calls == 1
    assert docs == ["doc-overview", "doc-domain-1"]
    assert diagrams == ["overview", "flow-1"]
    assert state is not None
    assert state.revision == head1
    assert state.inventory["domains"][0]["name"] == "待办"

    head2 = commit_file(repo, "app/modules/todos/service.py", "value = 2\n", "feat: 改待办")
    docs.clear()
    diagrams.clear()
    inventory_calls = 0

    async def fail_inventory(_client, _snapshot):
        raise AssertionError("增量更新不应重新规划业务域")

    monkeypatch.setattr(repo_wiki, "_inventory", fail_inventory)
    async with database.sessionmaker() as session:
        results = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work",
            "all",
            "incremental",
        )
        state = await wiki.get_state(session, "tester", project["name"], "repo-1")

    assert {item["slug"] for item in results} == {"doc-domain-1", "flow-1"}
    assert all(item["status"] == "done" for item in results)
    assert docs == ["doc-domain-1"]
    assert diagrams == ["flow-1"]
    assert state is not None and state.revision == head2

    pages = {page["slug"]: page for page in (await client.get(base)).json()}
    assert pages["overview"]["revision"] == head1[:12]
    assert pages["doc-overview"]["revision"] == head1[:12]
    assert pages["doc-domain-1"]["revision"] == head2[:12]
    assert pages["flow-1"]["revision"] == head2[:12]

    # 同一版本再次更新：直接返回空结果，不调用模型
    docs.clear()
    diagrams.clear()
    async with database.sessionmaker() as session:
        results = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work",
            "all",
            "incremental",
        )
    assert results == []
    assert docs == [] and diagrams == []

    # 改到未归属业务域的文件：回退全量重新规划
    head3 = commit_file(repo, "other/new.py", "print(1)\n", "feat: 新增模块")
    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    docs.clear()
    diagrams.clear()
    async with database.sessionmaker() as session:
        results = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work",
            "all",
            "incremental",
        )
        state = await wiki.get_state(session, "tester", project["name"], "repo-1")

    assert inventory_calls == 1
    assert {item["slug"] for item in results} == {
        "overview",
        "doc-overview",
        "doc-domain-1",
        "flow-1",
    }
    assert state is not None and state.revision == head3


@needs_git
async def test_generate_resumes_pages_already_saved_in_job(
    client, app, tmp_path, monkeypatch
):
    repo, head = init_repo(tmp_path)
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="续跑项目", repos=[repo_payload(str(repo))]),
        )
    ).json()
    base = f"{PREFIX}/projects/{project['name']}/wiki"

    saved = await client.put(
        f"{base}/flow-1",
        json={
            "title": "旧标题",
            "html": "<html>old</html>",
            "kind": "flow",
            "revision": head[:12],
            "repo": "repo-1",
        },
    )
    assert saved.status_code == 200

    diagrams: list[str] = []
    docs: list[str] = []

    async def fake_inventory(_client, _snapshot, workspace_context=""):  # noqa: ARG001
        return INVENTORY

    async def fake_render(_client, spec, *_args, **_kwargs):
        diagrams.append(spec.slug)
        return "<html>new</html>", {"meta": {"title": spec.title}}

    async def fake_render_doc(_client, spec, *_args, **_kwargs):
        docs.append(spec.slug)
        return "<html>doc</html>", "摘要"

    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    monkeypatch.setattr(repo_wiki, "_render", fake_render)
    monkeypatch.setattr(repo_wiki, "_render_doc", fake_render_doc)

    cutoff = datetime.now(UTC) - timedelta(seconds=5)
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
            resume_after=cutoff,
        )

    assert diagrams == ["overview"]
    assert docs == ["doc-overview", "doc-domain-1"]
    resumed = next(item for item in results if item["slug"] == "flow-1")
    assert resumed["status"] == "done"
    assert resumed["resumed"] is True
    assert resumed["saved"] == "旧标题"


@needs_git
async def test_retry_failed_pages_only_regenerates_failed_slug(
    client, app, tmp_path, monkeypatch
):
    repo, head = init_repo(tmp_path)
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="重试项目", repos=[repo_payload(str(repo))]),
        )
    ).json()

    docs: list[str] = []
    diagrams: list[str] = []
    fail_flow = True

    async def fake_inventory(_client, _snapshot, workspace_context=""):  # noqa: ARG001
        return INVENTORY

    async def fake_render(_client, spec, *_args, **_kwargs):
        if spec.slug == "flow-1" and fail_flow:
            raise ApiError(504, "AI_TIMEOUT", "AI 接口超时，请重试")
        diagrams.append(spec.slug)
        return "<html>ok</html>", {"meta": {"title": spec.title}}

    async def fake_render_doc(_client, spec, *_args, **_kwargs):
        docs.append(spec.slug)
        return "<html>doc</html>", "摘要"

    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    monkeypatch.setattr(repo_wiki, "_render", fake_render)
    monkeypatch.setattr(repo_wiki, "_render_doc", fake_render_doc)

    database = app.state.db
    async with database.sessionmaker() as session:
        first = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work",
        )
    failed = next(item for item in first if item["slug"] == "flow-1")
    assert failed["status"] == "failed"
    assert "AI 接口超时" in failed["error"]

    docs.clear()
    diagrams.clear()
    fail_flow = False
    async with database.sessionmaker() as session:
        retried = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work-retry",
            mode="retry",
            retry_pages=[{"slug": "flow-1", "title": "流程：创建待办"}],
            retry_inventory=INVENTORY,
        )
        state = await wiki.get_state(session, "tester", project["name"], "repo-1")

    assert [item["slug"] for item in retried] == ["flow-1"]
    assert retried[0]["status"] == "done"
    assert diagrams == ["flow-1"]
    assert docs == []
    assert state is not None and state.revision == head


@needs_git
async def test_retry_failed_matches_title_when_inventory_missing(
    client, app, tmp_path, monkeypatch
):
    repo, _head = init_repo(tmp_path)
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="重试重规划", repos=[repo_payload(str(repo))]),
        )
    ).json()
    diagrams: list[str] = []

    async def fake_inventory(_client, _snapshot, workspace_context=""):  # noqa: ARG001
        return INVENTORY

    async def fake_render(_client, spec, *_args, **_kwargs):
        diagrams.append(spec.slug)
        return "<html>ok</html>", {"meta": {"title": spec.title}}

    async def fake_render_doc(_client, spec, *_args, **_kwargs):  # noqa: ARG001
        return "<html>doc</html>", "摘要"

    monkeypatch.setattr(repo_wiki, "_inventory", fake_inventory)
    monkeypatch.setattr(repo_wiki, "_render", fake_render)
    monkeypatch.setattr(repo_wiki, "_render_doc", fake_render_doc)

    async with app.state.db.sessionmaker() as session:
        retried = await repo_wiki.generate(
            session,
            "tester",
            project["name"],
            "repo-1",
            FakeAi(),
            lambda *_args: None,
            tmp_path / "work-retry",
            mode="retry",
            retry_pages=[{"slug": "flow-9", "title": "流程：创建待办"}],
            retry_inventory=None,
        )

    assert [item["slug"] for item in retried] == ["flow-9"]
    assert retried[0]["status"] == "done"
    assert diagrams == ["flow-9"]
