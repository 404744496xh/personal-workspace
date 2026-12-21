"""从项目本地文件夹同步 AGENTS.md 与项目技能。"""

from tests.helpers import PREFIX, project_payload


def _repo(local_path):
    return {
        "id": "repo-local",
        "name": "本地仓库",
        "platform": "github",
        "url": None,
        "branch": "main",
        "localPath": str(local_path),
    }


async def _create_project(client, local_path):
    response = await client.post(
        f"{PREFIX}/projects",
        json=project_payload(repos=[_repo(local_path)]),
    )
    return response.json()


async def test_local_sync_agents_and_skills(client, tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "AGENTS.md").write_text("# 项目约定\n\n本地说明", encoding="utf-8")
    skill_dir = root / ".agents" / "skills" / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: demo-skill\n---\n\n# Demo\n\n正文", encoding="utf-8"
    )
    (skill_dir / "references").mkdir()
    (skill_dir / "references" / "a.md").write_text("参考", encoding="utf-8")
    (skill_dir / "node_modules").mkdir()
    (skill_dir / "node_modules" / "x.js").write_text("skip", encoding="utf-8")

    project = await _create_project(client, root)
    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/local-sync", json={}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["agents"] is True
    assert [item["slug"] for item in body["skills"]] == ["demo-skill"]

    agents = (await client.get(f"{PREFIX}/projects/{project['name']}/agents")).json()
    assert "本地说明" in agents["content"]

    skills = (await client.get(f"{PREFIX}/skills")).json()
    demo = next(item for item in skills if item["slug"] == "demo-skill")
    assert project["name"] in demo["projects"]
    assert demo["fileCount"] == 2

    detail = (await client.get(f"{PREFIX}/skills/{demo['name']}")).json()
    paths = {item["path"] for item in detail["files"]}
    assert paths == {"SKILL.md", "references/a.md"}

    # 再同步一次不产生重复技能，正文会更新
    (skill_dir / "SKILL.md").write_text(
        "---\nname: demo-skill\n---\n\n# Demo\n\n更新后的正文", encoding="utf-8"
    )
    again = await client.post(
        f"{PREFIX}/projects/{project['name']}/local-sync", json={}
    )
    assert again.status_code == 200
    assert len((await client.get(f"{PREFIX}/skills")).json()) == 1
    detail = (await client.get(f"{PREFIX}/skills/{demo['name']}")).json()
    assert "更新后的正文" in detail["content"]


async def test_local_sync_warns_when_files_missing(client, tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    project = await _create_project(client, root)
    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/local-sync", json={}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["agents"] is False
    assert body["skills"] == []
    assert any("AGENTS.md" in item for item in body["warnings"])
    assert any("SKILL.md" in item for item in body["warnings"])


async def test_local_sync_requires_local_path(client):
    response = await client.post(f"{PREFIX}/projects", json=project_payload())
    project = response.json()
    result = await client.post(
        f"{PREFIX}/projects/{project['name']}/local-sync", json={}
    )
    assert result.status_code == 400
