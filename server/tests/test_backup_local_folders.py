import base64
import io
import json
import re
import zipfile
from pathlib import Path

from tests.helpers import PREFIX, project_payload

PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/8ioAAAAASUVORK5CYII="
)
PNG_BYTES = base64.b64decode(PNG_B64)
SCENE = json.dumps(
    {"type": "excalidraw", "version": 2, "elements": [], "appState": {}, "files": {}}
)


def _write_project_folder(root):
    course = root / "课程"
    images = course / "images"
    images.mkdir(parents=True)
    (course / "指南.md").write_text(
        "# 指南\n\n![示意图](images/示意图.png)\n", encoding="utf-8"
    )
    (images / "示意图.png").write_bytes(PNG_BYTES)
    (course / "流程图.excalidraw").write_text(SCENE, encoding="utf-8")
    (course / "说明.txt").write_text("普通文本", encoding="utf-8")
    (course / "未引用.png").write_bytes(PNG_BYTES)
    (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (root / "package.json").write_text('{"name":"demo"}', encoding="utf-8")
    hidden = root / ".hidden"
    hidden.mkdir()
    (hidden / "secret.md").write_text("# secret", encoding="utf-8")
    git = root / ".git"
    git.mkdir()
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "config").write_text("[core]\n\trepositoryformatversion = 0\n", encoding="utf-8")
    node_modules = root / "node_modules" / "pkg"
    node_modules.mkdir(parents=True)
    (node_modules / "README.md").write_text("# 依赖", encoding="utf-8")


async def test_backup_export_excludes_local_folders_by_default(client, tmp_path):
    root = tmp_path / "repo"
    _write_project_folder(root)
    await client.post(
        f"{PREFIX}/projects",
        json=project_payload(
            title="培训项目",
            repos=[
                {
                    "id": "r1",
                    "name": "主仓",
                    "platform": "other",
                    "url": None,
                    "branch": "main",
                    "localPath": str(root),
                }
            ],
        ),
    )

    default_zip = await client.get(f"{PREFIX}/backup")
    assert default_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(default_zip.content)) as archive:
        assert "local_folders.json" not in archive.namelist()
        assert not any(name.startswith("local_folders/") for name in archive.namelist())


async def test_project_local_folder_export_and_restore_to_data_dir(client, tmp_path):
    root = tmp_path / "repo"
    _write_project_folder(root)
    created = await client.post(
        f"{PREFIX}/projects",
        json=project_payload(
            title="培训项目",
            repos=[
                {
                    "id": "r1",
                    "name": "主仓",
                    "platform": "other",
                    "url": None,
                    "branch": "main",
                    "localPath": str(root),
                }
            ],
        ),
    )
    old_project_name = created.json()["name"]

    exported = await client.post(
        f"{PREFIX}/backup/export", data={"includeProjectFolders": "true"}
    )
    assert exported.status_code == 200, exported.text
    assert exported.headers["x-local-folders"] == "1"
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert "local_folders.json" in archive.namelist()
        records = json.loads(archive.read("local_folders.json"))
        assert records[0]["kind"] == "project"
        assert records[0]["name"] == "培训项目"
        assert records[0]["project"] == old_project_name
        assert records[0]["repoId"] == "r1"
        inner = zipfile.ZipFile(io.BytesIO(archive.read(records[0]["file"])))
        inner_names = set(inner.namelist())
        assert "课程/指南.md" in inner_names
        assert "课程/流程图.excalidraw" in inner_names
        assert "课程/images/示意图.png" in inner_names
        assert "课程/说明.txt" in inner_names
        assert "课程/未引用.png" in inner_names
        assert "app.py" in inner_names
        assert "package.json" in inner_names
        assert ".hidden/secret.md" in inner_names
        assert ".git/HEAD" in inner_names
        assert ".git/config" in inner_names
        assert not any("node_modules" in name for name in inner_names)

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", exported.content, "application/zip")},
    )
    assert imported.status_code == 200, imported.text

    # 项目本地文件夹不再还原成笔记页文件夹
    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    assert tree["folders"] == []
    assert tree["items"] == []

    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert len(projects) == 1
    project = projects[0]
    assert project["title"] == "培训项目"
    local_path = project["repos"][0]["localPath"]
    assert local_path and local_path != str(root)
    assert "imported-repos" in local_path
    restored = Path(local_path)
    assert restored.is_dir()
    assert (restored / "app.py").read_text(encoding="utf-8") == "print('hello')\n"
    assert (restored / "package.json").read_text(encoding="utf-8") == '{"name":"demo"}'
    assert (restored / ".hidden" / "secret.md").read_text(encoding="utf-8") == "# secret"
    assert (restored / "课程" / "说明.txt").read_text(encoding="utf-8") == "普通文本"
    assert (restored / "课程" / "images" / "示意图.png").read_bytes() == PNG_BYTES
    assert (restored / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"
    assert "[core]" in (restored / ".git" / "config").read_text(encoding="utf-8")
    assert not (restored / "node_modules").exists()


async def test_uploaded_notebook_local_folder_export_and_restore(client):
    markdown = "# 课堂笔记\n\n![像素](images/像素.png)\n"
    exported = await client.post(
        f"{PREFIX}/backup/export",
        data={"includeProjectFolders": "false", "notebookFolder": "我的学习"},
        files=[
            ("localFiles", ("课堂/课堂笔记.md", markdown.encode("utf-8"), "text/markdown")),
            ("localFiles", ("课堂/images/像素.png", PNG_BYTES, "image/png")),
            ("localFiles", ("课堂/其他.txt", b"ignored", "text/plain")),
        ],
    )
    assert exported.status_code == 200, exported.text
    assert exported.headers["x-local-folders"] == "1"

    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", exported.content, "application/zip")},
    )
    assert imported.status_code == 200, imported.text

    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    by_title = {folder["title"]: folder for folder in tree["folders"]}
    assert by_title["课堂"]["parentId"] == by_title["我的学习"]["id"]
    note_item = tree["items"][0]
    assert note_item["title"] == "课堂笔记"
    assert note_item["folderId"] == by_title["课堂"]["id"]
    note = (await client.get(f"{PREFIX}/notes/{note_item['name']}")).json()
    assert re.search(r"!\[像素\]\(/attachments/[0-9a-f-]{36}\)", note["content"])


async def test_missing_local_folder_is_skipped_without_failing_export(client, tmp_path):
    await client.post(
        f"{PREFIX}/projects",
        json=project_payload(
            title="空项目",
            repos=[
                {
                    "id": "r1",
                    "name": "不存在",
                    "platform": "other",
                    "url": None,
                    "branch": "main",
                    "localPath": str(tmp_path / "missing"),
                }
            ],
        ),
    )
    exported = await client.post(
        f"{PREFIX}/backup/export", data={"includeProjectFolders": "true"}
    )
    assert exported.status_code == 200
    assert exported.headers["x-local-folders"] == "0"
    assert int(exported.headers["x-local-folders-skipped"]) >= 1
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert "local_folders.json" not in archive.namelist()
