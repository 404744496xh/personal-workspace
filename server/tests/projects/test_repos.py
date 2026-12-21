"""项目仓库列表与按仓库的 Git 历史。"""

import io
import json
import os
import shutil
import subprocess
import zipfile

import pytest

from tests.helpers import PREFIX, project_payload


def repo_payload(name: str, url: str = "", **overrides):
    payload = {
        "id": "",
        "name": name,
        "platform": "github" if url else "other",
        "url": url or None,
        "branch": "main",
    }
    payload.update(overrides)
    return payload


def commit_payload(hash_: str, **overrides):
    payload = {
        "hash": hash_,
        "parents": [],
        "author": "tester",
        "authoredAt": "2026-12-10T10:00:00+08:00",
        "subject": "feat: 示例",
        "body": "",
        "refs": ["main"],
    }
    payload.update(overrides)
    return payload


async def test_project_repos_roundtrip(client):
    created = await client.post(
        f"{PREFIX}/projects",
        json=project_payload(repos=[repo_payload("前端", "https://github.com/x/web"),
                                    repo_payload("后端", "https://github.com/x/api")]),
    )
    assert created.status_code == 200
    body = created.json()
    assert [item["name"] for item in body["repos"]] == ["前端", "后端"]
    assert all(item["id"] for item in body["repos"])
    assert body["repos"][0]["platform"] == "github"

    # 重复 url 去重，空 name 允许
    updated = await client.put(
        f"{PREFIX}/projects/{body['name']}",
        json={
            "title": body["title"],
            "modules": body["modules"],
            "repos": [
                repo_payload("前端", "https://github.com/x/web"),
                repo_payload("前端副本", "https://github.com/x/web"),
            ],
        },
    )
    assert updated.status_code == 200
    assert len(updated.json()["repos"]) == 1

    cleared = await client.put(
        f"{PREFIX}/projects/{body['name']}",
        json={"title": body["title"], "modules": body["modules"], "repos": []},
    )
    assert cleared.json()["repos"] == []


async def test_project_repos_limit(client):
    repos = [repo_payload(f"r{i}", f"https://github.com/x/r{i}") for i in range(11)]
    response = await client.post(
        f"{PREFIX}/projects", json=project_payload(repos=repos)
    )
    assert response.status_code == 400


async def test_git_history_per_repo(client):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                repos=[repo_payload("前端", "https://github.com/x/web"),
                       repo_payload("后端", "https://github.com/x/api")]
            ),
        )
    ).json()
    front, back = project["repos"][0]["id"], project["repos"][1]["id"]

    saved = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        params={"repo": front},
        json={"commits": [commit_payload("a" * 40)]},
    )
    assert saved.status_code == 200
    saved = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        params={"repo": back},
        json={"commits": [commit_payload("b" * 40, subject="backend")]},
    )
    assert saved.status_code == 200

    merged = (await client.get(f"{PREFIX}/projects/{project['name']}/git")).json()
    assert {item["repo"] for item in merged["commits"]} == {front, back}
    assert {item["id"] for item in merged["repos"]} == {front, back}
    counts = {item["id"]: item["commitCount"] for item in merged["repos"]}
    assert counts == {front: 1, back: 1}

    only_front = (
        await client.get(
            f"{PREFIX}/projects/{project['name']}/git", params={"repo": front}
        )
    ).json()
    assert [item["hash"] for item in only_front["commits"]] == ["a" * 40]

    # 有仓库时写入必须指定仓库
    ambiguous = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [commit_payload("c" * 40)]},
    )
    assert ambiguous.status_code == 400

    deleted = await client.delete(
        f"{PREFIX}/projects/{project['name']}/git",
        params={"repo": front, "confirm": "true"},
    )
    assert deleted.status_code == 204
    remaining = (await client.get(f"{PREFIX}/projects/{project['name']}/git")).json()
    assert {item["repo"] for item in remaining["commits"]} == {back}


async def test_legacy_git_moves_to_first_repo(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    saved = await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        json={"commits": [commit_payload("d" * 40)]},
    )
    assert saved.status_code == 200
    assert saved.json()["commits"][0]["repo"] == ""

    updated = await client.put(
        f"{PREFIX}/projects/{project['name']}",
        json={
            "title": project["title"],
            "modules": project["modules"],
            "repos": [repo_payload("前端", "https://github.com/x/web")],
        },
    )
    first_repo = updated.json()["repos"][0]["id"]
    history = (await client.get(f"{PREFIX}/projects/{project['name']}/git")).json()
    assert [item["repo"] for item in history["commits"]] == [first_repo]
    assert history["repos"][0]["id"] == first_repo
    assert history["repos"][0]["commitCount"] == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="本机没有 git")
async def test_git_sync_reads_local_repository(client, tmp_path):
    repo = tmp_path / "demo"
    repo.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
        "GIT_AUTHOR_DATE": "2026-12-10T10:00:00+08:00",
        "GIT_COMMITTER_DATE": "2026-12-10T10:00:00+08:00",
    }
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=env)
    (repo / "a.txt").write_text("one", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, env=env)
    subprocess.run(["git", "commit", "-q", "-m", "feat: 初始提交"], cwd=repo, check=True, env=env)
    (repo / "b.txt").write_text("two", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, env=env)
    subprocess.run(["git", "commit", "-q", "-m", "fix: 第二个提交"], cwd=repo, check=True, env=env)

    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                repos=[repo_payload("demo", "", localPath=str(repo))]
            ),
        )
    ).json()
    repo_id = project["repos"][0]["id"]

    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/git/sync", json={"repo": repo_id}
    )
    assert response.status_code == 200, response.text
    assert response.json()["commitCount"] == 2

    history = (await client.get(f"{PREFIX}/projects/{project['name']}/git")).json()
    assert len(history["commits"]) == 2
    subjects = [item["subject"] for item in history["commits"]]
    assert subjects == ["fix: 第二个提交", "feat: 初始提交"]
    assert all(item["authoredAt"].endswith("+08:00") for item in history["commits"])
    assert history["commits"][0]["parents"]
    # 列表不返回文件变更内容，详情才带上
    assert history["commits"][0]["files"] == []
    detail = (
        await client.get(
            f"{PREFIX}/projects/{project['name']}/git/{history['commits'][0]['hash']}",
            params={"repo": repo_id},
        )
    ).json()
    assert [(item["path"], item["status"]) for item in detail["files"]] == [
        ("b.txt", "A")
    ]
    branches = history["repos"][0]["branches"]
    assert branches and any(item["current"] for item in branches)
    assert all(item["tip"] for item in branches)


async def test_git_sync_requires_local_path(client):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(repos=[repo_payload("demo", "https://github.com/x/y")]),
        )
    ).json()
    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/git/sync",
        json={"repo": project["repos"][0]["id"]},
    )
    assert response.status_code == 400


async def test_backup_keeps_repos_and_repo_history(client):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(repos=[repo_payload("前端", "https://github.com/x/web")]),
        )
    ).json()
    repo_id = project["repos"][0]["id"]
    await client.put(
        f"{PREFIX}/projects/{project['name']}/git",
        params={"repo": repo_id},
        json={"commits": [commit_payload("e" * 40)]},
    )

    export = await client.get(f"{PREFIX}/backup")
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        entries = [
            json.loads(line)
            for line in archive.read("data.ndjson").decode().splitlines()
            if line.strip()
        ]
    git_entry = next(item for item in entries if item["type"] == "git")
    assert git_entry["data"]["repo"] == repo_id

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200
    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert len(projects[0]["repos"]) == 1
    new_repo = projects[0]["repos"][0]["id"]
    history = (await client.get(f"{PREFIX}/projects/{projects[0]['name']}/git")).json()
    assert [item["repo"] for item in history["commits"]] == [new_repo]
