import base64
import io
import json
import re
import zipfile

from tests.helpers import PREFIX, diagram_payload, note_payload

PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/8ioAAAAASUVORK5CYII="
)
PNG_BYTES = base64.b64decode(PNG_B64)
EXCALIDRAW_SCENE = json.dumps(
    {"type": "excalidraw", "version": 2, "elements": [], "appState": {}, "files": {}}
)


def make_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in entries.items():
            archive.writestr(path, data)
    return buffer.getvalue()


async def _upload(client, filename: str, data: bytes, folder_id: str | None = None):
    params = {"folderId": folder_id} if folder_id else None
    return await client.post(
        f"{PREFIX}/notebook/import",
        params=params,
        files={"file": (filename, data, "application/octet-stream")},
    )


async def test_import_zip_preserves_tree_notes_diagrams_and_images(client):
    note_md = (
        "# 第一课\n\n"
        "![示意图](../图片/示意图.png)\n\n"
        "```excalidraw\n流程图\n```\n"
    ).encode()
    package = make_zip(
        {
            "课程/笔记一/第一课.md": note_md,
            "课程/图片/示意图.png": PNG_BYTES,
            "课程/笔记一/流程图.excalidraw": EXCALIDRAW_SCENE.encode("utf-8"),
            "空文件夹/": b"",
            "课程/说明.txt": b"ignore me",
            "课程/笔记一/备注.canvas": b"{}",
            "__MACOSX/课程/._第一课.md": b"junk",
            "../evil.md": b"bad",
        }
    )

    imported = await _upload(client, "学习包.zip", package)
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["foldersCreated"] == 3  # 课程、笔记一、空文件夹（图片目录不建空文件夹）
    assert body["notesImported"] == 1
    assert body["diagramsImported"] == 1
    assert body["imagesImported"] == 1
    assert body["ignoredFiles"] == 2  # 说明.txt、备注.canvas；__MACOSX 与越界路径直接跳过

    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    by_title = {folder["title"]: folder for folder in tree["folders"]}
    assert set(by_title) == {"课程", "笔记一", "空文件夹"}
    assert by_title["笔记一"]["parentId"] == by_title["课程"]["id"]
    items = {item["title"]: item for item in tree["items"]}
    assert set(items) == {"第一课", "流程图"}
    assert items["第一课"]["folderId"] == by_title["笔记一"]["id"]
    assert items["流程图"]["folderId"] == by_title["笔记一"]["id"]

    note = (await client.get(f"{PREFIX}/notes/{items['第一课']['name']}")).json()
    assert note["purpose"] == "study"
    assert re.search(r"!\[示意图\]\(/attachments/[0-9a-f-]{36}\)", note["content"])
    assert "../图片/示意图.png" not in note["content"]
    # 笔记里的 excalidraw 引用已映射到新导入的图
    assert f"```excalidraw\n{items['流程图']['name']}\n```" in note["content"]
    attachment_id = re.search(r"/attachments/([0-9a-f-]{36})", note["content"]).group(1)
    image = await client.get(f"/attachments/{attachment_id}")
    assert image.status_code == 200
    assert image.content == PNG_BYTES

    # 导出：目录树、Markdown、Excalidraw、图片与相对链接
    exported = await client.get(f"{PREFIX}/notebook/export")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        names = set(archive.namelist())
        assert "课程/" in names
        assert "课程/笔记一/" in names
        assert "空文件夹/" in names
        assert "课程/笔记一/第一课.md" in names
        assert "课程/笔记一/流程图.excalidraw" in names
        assets = [name for name in names if name.startswith("__notebook_assets__/")]
        assert len(assets) == 1
        assert archive.read(assets[0]) == PNG_BYTES
        exported_md = archive.read("课程/笔记一/第一课.md").decode("utf-8")
        assert "../__notebook_assets__/" in exported_md
        assert "```excalidraw\n流程图\n```" in exported_md
        assert archive.read("课程/笔记一/流程图.excalidraw").decode("utf-8") == EXCALIDRAW_SCENE

    # 再导入导出包：文件夹复用、内容生成新记录且引用重新可用
    again = await _upload(client, "导出.zip", exported.content)
    assert again.status_code == 200
    again_body = again.json()
    assert again_body["foldersCreated"] == 0
    assert again_body["notesImported"] == 1
    assert again_body["diagramsImported"] == 1
    assert again_body["imagesImported"] == 1

    tree2 = (await client.get(f"{PREFIX}/notebook/tree")).json()
    assert len(tree2["folders"]) == 3
    titles = [item["title"] for item in tree2["items"]]
    assert titles.count("第一课") == 2
    assert titles.count("流程图") == 2


async def test_import_single_markdown_and_excalidraw_into_folder(client):
    folder = (
        await client.post(f"{PREFIX}/notebook/folders", json={"title": "单文件"})
    ).json()
    markdown = (
        "# 速记\n\n![像素](data:image/png;base64," + PNG_B64 + ")\n"
    ).encode("utf-8")
    imported_md = await _upload(client, "课程速记.md", markdown, folder["id"])
    assert imported_md.status_code == 200
    body = imported_md.json()
    assert body["notesImported"] == 1
    assert body["imagesImported"] == 1
    assert body["foldersCreated"] == 0

    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    note_item = next(item for item in tree["items"] if item["title"] == "课程速记")
    assert note_item["folderId"] == folder["id"]
    note = (await client.get(f"{PREFIX}/notes/{note_item['name']}")).json()
    assert re.search(r"!\[像素\]\(/attachments/[0-9a-f-]{36}\)", note["content"])
    assert body["warnings"] == []

    exported_note = await client.get(
        f"{PREFIX}/notebook/export/note/{note_item['name']}"
    )
    assert exported_note.status_code == 200
    assert exported_note.headers["content-type"].startswith("text/markdown")
    exported_text = exported_note.text
    assert f"data:image/png;base64,{PNG_B64}" in exported_text
    assert "attachment; filename" in exported_note.headers["content-disposition"]

    imported_diagram = await _upload(
        client,
        "知识图.excalidraw",
        EXCALIDRAW_SCENE.encode("utf-8"),
        folder["id"],
    )
    assert imported_diagram.status_code == 200
    assert imported_diagram.json()["diagramsImported"] == 1
    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    diagram_item = next(item for item in tree["items"] if item["title"] == "知识图")
    assert diagram_item["folderId"] == folder["id"]

    exported_diagram = await client.get(
        f"{PREFIX}/notebook/export/diagram/{diagram_item['name']}"
    )
    assert exported_diagram.status_code == 200
    assert ".excalidraw" in exported_diagram.headers["content-disposition"]
    assert json.loads(exported_diagram.text)["elements"] == []


async def test_export_excludes_work_items_and_import_rejects_bad_files(client):
    await client.post(f"{PREFIX}/notes", json=note_payload(title="应用文档"))
    await client.post(f"{PREFIX}/diagrams", json=diagram_payload(title="应用图"))
    exported = await client.get(f"{PREFIX}/notebook/export")
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert archive.namelist() == []

    work_note = (await client.get(f"{PREFIX}/notes")).json()[0]
    assert (
        await client.get(f"{PREFIX}/notebook/export/note/{work_note['name']}")
    ).status_code == 404
    assert (await _upload(client, "foo.txt", b"hello")).status_code == 400
    assert (await _upload(client, "bad.zip", b"not a zip")).status_code == 400
    assert (
        await _upload(client, "bad.excalidraw", b'{"type":"excalidraw"}')
    ).status_code == 400
    assert (
        await _upload(client, "too.md", b"# hi", folder_id="missing-folder")
    ).status_code == 400
