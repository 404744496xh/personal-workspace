import json
import zipfile
from io import BytesIO

from sqlalchemy import select

from app.modules.apis.models import ApiCallHistory
from app.modules.projects.models import ProjectGitHistory
from app.modules.wiki.models import ProjectWikiState
from tests.helpers import PREFIX, note_payload, project_payload

PAGE_API = "/workspace/api"


async def test_backup_preserves_git_branches_wiki_state_templates_attachments_and_index(
    client, app
):
    created = await client.post(
        f"{PREFIX}/projects",
        json=project_payload(
            title="完整备份",
            repos=[
                {
                    "id": "r1",
                    "name": "主仓",
                    "platform": "other",
                    "url": None,
                    "branch": "main",
                    "localPath": None,
                }
            ],
        ),
    )
    project_name = created.json()["name"]
    saved_git = await client.put(
        f"{PREFIX}/projects/{project_name}/git",
        params={"repo": "r1"},
        json={
            "commits": [
                {
                    "hash": "abcdef1",
                    "subject": "初始化",
                    "authoredAt": "2026-12-01T10:00:00+08:00",
                }
            ]
        },
    )
    assert saved_git.status_code == 200, saved_git.text
    async with app.state.db.sessionmaker() as session:
        git_row = await session.scalar(
            select(ProjectGitHistory).where(ProjectGitHistory.project == project_name)
        )
        git_row.branches = [
            {
                "name": "main",
                "remote": False,
                "current": True,
                "tip": "abcdef1",
                "ahead": 0,
                "behind": 0,
            }
        ]
        session.add(
            ProjectWikiState(
                name="wiki-state-1",
                owner="tester",
                project=project_name,
                repo="r1",
                revision="abcdef1",
                inventory={"modules": ["核心"]},
            )
        )
        session.add(
            ApiCallHistory(
                name="history-1",
                owner="tester",
                project=project_name,
                request_name=None,
                title="历史请求",
                method="GET",
                url="/demo",
                snapshot={"title": "历史请求", "method": "GET", "url": "/demo"},
                status_code=200,
                status_text="OK",
                duration_ms=12,
                size_bytes=34,
            )
        )
        await session.commit()

    await client.put(
        f"{PAGE_API}/note-templates",
        json={"templates": [{"name": "周会", "content": "## 议题"}]},
    )
    uploaded = await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("说明.txt", "未被正文引用的附件".encode(), "text/plain")},
    )
    assert uploaded.status_code == 200, uploaded.text
    attachment_url = uploaded.json()["url"]
    await client.post(
        f"{PREFIX}/notes",
        json=note_payload(title="索引文档", content="# 索引\n\n备份恢复后仍应可检索：独有词语甲乙丙。"),
    )

    exported = await client.get(f"{PREFIX}/backup")
    assert exported.status_code == 200
    with zipfile.ZipFile(BytesIO(exported.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        attachment_urls = [item["url"] for item in manifest["attachments"]]
        assert attachment_url in attachment_urls

    # 导出后改掉模板、再传一个附件，覆盖恢复后应回到备份里的状态
    await client.put(
        f"{PAGE_API}/note-templates",
        json={"templates": [{"name": "新模板", "content": "new"}]},
    )
    await client.post(
        f"{PREFIX}/attachments",
        files={"file": ("多余.txt", b"extra", "text/plain")},
    )
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", exported.content, "application/zip")},
    )
    assert imported.status_code == 200, imported.text

    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert len(projects) == 1
    new_project_name = projects[0]["name"]
    history = (await client.get(f"{PREFIX}/projects/{new_project_name}/git")).json()
    assert history["repos"][0]["branches"][0]["name"] == "main"
    assert [item["hash"] for item in history["commits"]] == ["abcdef1"]

    async with app.state.db.sessionmaker() as session:
        states = list(
            (await session.scalars(select(ProjectWikiState))).all()
        )
    assert len(states) == 1
    assert states[0].project == new_project_name
    assert states[0].revision == "abcdef1"
    assert states[0].inventory == {"modules": ["核心"]}

    templates = (await client.get(f"{PAGE_API}/note-templates")).json()
    assert templates == {"templates": [{"name": "周会", "content": "## 议题"}]}

    attachments = (await client.get(f"{PREFIX}/attachments")).json()
    assert [item["filename"] for item in attachments] == ["说明.txt"]
    content = await client.get(attachments[0]["url"])
    assert content.status_code == 200
    assert content.content == "未被正文引用的附件".encode()

    hits = (await client.get(f"{PREFIX}/search", params={"q": "独有词语甲乙丙"})).json()
    assert any(hit["title"] == "索引文档" for hit in hits["hits"])

    history = (await client.get(f"{PREFIX}/apis/history")).json()
    assert len(history) == 1
    assert history[0]["title"] == "历史请求"
    assert history[0]["project"] == new_project_name


async def test_replace_import_clears_templates_when_backup_has_none(client):
    exported = await client.get(f"{PREFIX}/backup")
    assert exported.status_code == 200
    await client.put(
        f"{PAGE_API}/note-templates",
        json={"templates": [{"name": "新增模板", "content": "内容"}]},
    )
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", exported.content, "application/zip")},
    )
    assert imported.status_code == 200, imported.text
    templates = (await client.get(f"{PAGE_API}/note-templates")).json()
    assert templates == {"templates": None}
