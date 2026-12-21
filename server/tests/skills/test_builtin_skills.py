import io
import json
import zipfile

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  注册模型
from app.core.config import Settings
from app.core.db import Base, Database
from app.main import create_app
from tests.helpers import PREFIX

TOKEN = "test-token"
OWNER = "tester"


def _skill_md(name: str, description: str) -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n# {name}\n{description}\n"


def _client(app) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


@pytest.fixture
async def builtin_app(tmp_path):
    repo_wiki = tmp_path / "skills" / "repo-wiki"
    repo_wiki.mkdir(parents=True)
    (repo_wiki / "SKILL.md").write_text(
        _skill_md("repo-wiki", "生成项目架构 wiki"), encoding="utf-8"
    )

    archify = tmp_path / "archify"
    (archify / "bin").mkdir(parents=True)
    (archify / "bin" / "archify.mjs").write_text("// fake", encoding="utf-8")
    (archify / "SKILL.md").write_text(_skill_md("archify", "渲染架构图"), encoding="utf-8")

    settings = Settings(
        database_url="sqlite+aiosqlite://",
        workspace_token=TOKEN,
        workspace_owner=OWNER,
        data_dir=str(tmp_path / "data"),
        storage_backend="local",
        auto_report_enabled=False,
        builtin_skills_enabled=True,
        builtin_skills_dir=str(tmp_path / "skills"),
        archify_dir=str(archify),
    )
    application = create_app(settings)
    await application.state.db.dispose()
    application.state.db = Database("sqlite+aiosqlite://", poolclass=StaticPool)
    async with application.state.db.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield application
    await application.state.db.dispose()


async def _register(client: AsyncClient, username: str) -> None:
    response = await client.post(
        f"{PREFIX}/auth/register",
        json={"username": username, "password": "secret12345"},
    )
    assert response.status_code == 200


async def test_builtin_skills_visible_to_every_user(builtin_app):
    async with _client(builtin_app) as alice:
        await _register(alice, "alice")
        listed = (await alice.get(f"{PREFIX}/skills")).json()
        assert {item["slug"] for item in listed} == {"repo-wiki", "archify"}
        assert all(item["builtin"] is True for item in listed)

        detail = (await alice.get(f"{PREFIX}/skills/builtin-repo-wiki")).json()
        assert detail["builtin"] is True
        assert detail["content"].startswith("---")
        assert [item["path"] for item in detail["files"]] == ["SKILL.md"]
        single = await alice.get(
            f"{PREFIX}/skills/builtin-repo-wiki/file", params={"path": "SKILL.md"}
        )
        assert single.status_code == 200
        assert "repo-wiki" in single.text

    async with _client(builtin_app) as bob:
        await _register(bob, "bob")
        listed = (await bob.get(f"{PREFIX}/skills")).json()
        assert {item["slug"] for item in listed} == {"repo-wiki", "archify"}


async def test_builtin_skill_is_read_only(builtin_app):
    async with _client(builtin_app) as client:
        await _register(client, "carol")
        updated = await client.put(
            f"{PREFIX}/skills/builtin-archify",
            json={"title": "改不了", "slug": "archify"},
        )
        assert updated.status_code == 400
        assert updated.json()["error"]["code"] == "BUILTIN_SKILL"

        projects = await client.put(
            f"{PREFIX}/skills/builtin-archify/projects", json={"projects": []}
        )
        assert projects.status_code == 400

        deleted = await client.delete(
            f"{PREFIX}/skills/builtin-archify", params={"confirm": "true"}
        )
        assert deleted.status_code == 400
        assert deleted.json()["error"]["code"] == "BUILTIN_SKILL"


async def test_builtin_skills_excluded_from_backup(builtin_app):
    async with _client(builtin_app) as client:
        await _register(client, "dave")
        export = await client.get(f"{PREFIX}/backup")
        assert export.status_code == 200
        with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            text = archive.read("data.ndjson").decode()
        assert manifest["counts"]["skills"] == 0
        assert "builtin-repo-wiki" not in text
        assert "builtin-archify" not in text


async def test_builtin_shadows_same_slug_user_copy(builtin_app):
    async with _client(builtin_app) as client:
        await _register(client, "erin")

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("SKILL.md", _skill_md("repo-wiki", "我自己的版本"))
        uploaded = await client.post(
            f"{PREFIX}/skills",
            files={"file": ("repo-wiki.zip", buffer.getvalue(), "application/zip")},
        )
        assert uploaded.status_code == 200
        own_name = uploaded.json()["imported"][0]["name"]
        assert uploaded.json()["imported"][0]["slug"] == "repo-wiki"

        listed = (await client.get(f"{PREFIX}/skills")).json()
        repo_wiki = [item for item in listed if item["slug"] == "repo-wiki"]
        assert len(repo_wiki) == 1
        assert repo_wiki[0]["builtin"] is True
        assert repo_wiki[0]["description"] == "生成项目架构 wiki"
        # 内置的 archify 仍然可见
        assert any(item["slug"] == "archify" for item in listed)

        # 用户自己的同 slug 记录仍在，按 name 可直接读到，只是不在列表里出现
        own = (await client.get(f"{PREFIX}/skills/{own_name}")).json()
        assert own["description"] == "我自己的版本"
        assert own["builtin"] is False
