from tests.helpers import PREFIX, diagram_payload, note_payload


async def test_notes_isolated_by_purpose(client):
    work = (await client.post(f"{PREFIX}/notes", json=note_payload(title="应用文档"))).json()
    study = (
        await client.post(
            f"{PREFIX}/notes", json=note_payload(title="学习笔记", purpose="study")
        )
    ).json()
    assert work["purpose"] == "work"
    assert study["purpose"] == "study"

    default_titles = [item["title"] for item in (await client.get(f"{PREFIX}/notes")).json()]
    assert default_titles == ["应用文档"]
    study_titles = [
        item["title"]
        for item in (
            await client.get(f"{PREFIX}/notes", params={"purpose": "study"})
        ).json()
    ]
    assert study_titles == ["学习笔记"]

    # 更新时不传 purpose 保持学习用途
    updated = await client.put(
        f"{PREFIX}/notes/{study['name']}",
        json=note_payload(title="学习笔记 2", content="复习内容"),
    )
    assert updated.json()["purpose"] == "study"
    assert (await client.get(f"{PREFIX}/notes/{study['name']}")).json()["purpose"] == "study"

    invalid = await client.post(
        f"{PREFIX}/notes", json=note_payload(title="非法", purpose="other")
    )
    assert invalid.status_code == 400


async def test_diagrams_isolated_by_purpose(client):
    work = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(title="应用流程图"))
    ).json()
    study = (
        await client.post(
            f"{PREFIX}/diagrams", json=diagram_payload(title="知识图", purpose="study")
        )
    ).json()
    assert work["purpose"] == "work"
    assert study["purpose"] == "study"

    default_titles = [
        item["title"] for item in (await client.get(f"{PREFIX}/diagrams")).json()
    ]
    assert default_titles == ["应用流程图"]
    study_titles = [
        item["title"]
        for item in (
            await client.get(f"{PREFIX}/diagrams", params={"purpose": "study"})
        ).json()
    ]
    assert study_titles == ["知识图"]

    updated = await client.put(
        f"{PREFIX}/diagrams/{study['name']}",
        json={"scene": '{"type":"excalidraw","elements":[],"appState":{}}'},
    )
    assert updated.json()["purpose"] == "study"


async def test_notebook_tree_only_contains_study_items(client):
    work_note = (await client.post(f"{PREFIX}/notes", json=note_payload(title="应用文档"))).json()
    study_note = (
        await client.post(
            f"{PREFIX}/notes", json=note_payload(title="学习笔记", purpose="study")
        )
    ).json()
    work_diagram = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(title="应用图"))
    ).json()
    study_diagram = (
        await client.post(
            f"{PREFIX}/diagrams", json=diagram_payload(title="学习图", purpose="study")
        )
    ).json()

    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    assert {(item["kind"], item["name"]) for item in tree["items"]} == {
        ("note", study_note["name"]),
        ("diagram", study_diagram["name"]),
    }

    folder = (await client.post(f"{PREFIX}/notebook/folders", json={"title": "学习"})).json()
    rejected = await client.put(
        f"{PREFIX}/notebook/items/note/{work_note['name']}", json={"folderId": folder["id"]}
    )
    assert rejected.status_code == 400
    assert "学习笔记" in rejected.json()["error"]["message"]
    rejected_diagram = await client.put(
        f"{PREFIX}/notebook/items/diagram/{work_diagram['name']}",
        json={"folderId": folder["id"]},
    )
    assert rejected_diagram.status_code == 400

    accepted = await client.put(
        f"{PREFIX}/notebook/items/note/{study_note['name']}",
        json={"folderId": folder["id"]},
    )
    assert accepted.status_code == 200


async def test_search_hit_carries_purpose(client):
    work = (await client.post(f"{PREFIX}/notes", json=note_payload(title="培训应用"))).json()
    study = (
        await client.post(
            f"{PREFIX}/notes", json=note_payload(title="培训学习", purpose="study")
        )
    ).json()
    hits = (await client.get(f"{PREFIX}/search", params={"q": "培训"})).json()["hits"]
    by_name = {hit["name"]: hit for hit in hits}
    assert by_name[work["name"]]["purpose"] == "work"
    assert by_name[work["name"]]["meta"] == "文档"
    assert by_name[study["name"]]["purpose"] == "study"
    assert by_name[study["name"]]["meta"] == "学习笔记"


async def test_backup_preserves_purpose(client):
    await client.post(f"{PREFIX}/notes", json=note_payload(title="应用文档"))
    await client.post(f"{PREFIX}/notes", json=note_payload(title="学习笔记", purpose="study"))
    await client.post(f"{PREFIX}/diagrams", json=diagram_payload(title="应用图"))
    await client.post(
        f"{PREFIX}/diagrams", json=diagram_payload(title="学习图", purpose="study")
    )
    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200

    work_notes = (await client.get(f"{PREFIX}/notes")).json()
    study_notes = (
        await client.get(f"{PREFIX}/notes", params={"purpose": "study"})
    ).json()
    assert [item["title"] for item in work_notes] == ["应用文档"]
    assert [item["title"] for item in study_notes] == ["学习笔记"]
    work_diagrams = (await client.get(f"{PREFIX}/diagrams")).json()
    study_diagrams = (
        await client.get(f"{PREFIX}/diagrams", params={"purpose": "study"})
    ).json()
    assert [item["title"] for item in work_diagrams] == ["应用图"]
    assert [item["title"] for item in study_diagrams] == ["学习图"]
    tree = (await client.get(f"{PREFIX}/notebook/tree")).json()
    assert {item["title"] for item in tree["items"]} == {"学习笔记", "学习图"}


async def test_study_content_is_stored_in_separate_tables(app, client):
    from sqlalchemy import inspect, select

    from app.modules.diagrams.models import Diagram
    from app.modules.notebook.models import NotebookDiagram, NotebookNote
    from app.modules.notes.models import Note

    study_note = (
        await client.post(
            f"{PREFIX}/notes",
            json=note_payload(
                title="学习笔记",
                purpose="study",
                project="p1",
                tags=["标签"],
                todos=["todo-1"],
            ),
        )
    ).json()
    work_note = (
        await client.post(
            f"{PREFIX}/notes", json=note_payload(title="应用文档", project="p1")
        )
    ).json()
    study_diagram = (
        await client.post(
            f"{PREFIX}/diagrams",
            json=diagram_payload(
                title="学习图", purpose="study", project="p1", todos=["todo-1"]
            ),
        )
    ).json()
    work_diagram = (
        await client.post(
            f"{PREFIX}/diagrams", json=diagram_payload(title="应用图", project="p1")
        )
    ).json()

    # 学习笔记只有学习内容字段，项目/标签/待办不会保存
    assert study_note["project"] is None
    assert study_note["tags"] == []
    assert study_note["todos"] == []
    assert study_diagram["project"] is None
    assert study_diagram["todos"] == []
    assert work_note["purpose"] == "work"
    assert work_diagram["purpose"] == "work"

    note_columns = {column.name for column in inspect(Note.__table__).columns}
    diagram_columns = {column.name for column in inspect(Diagram.__table__).columns}
    notebook_note_columns = {
        column.name for column in inspect(NotebookNote.__table__).columns
    }
    notebook_diagram_columns = {
        column.name for column in inspect(NotebookDiagram.__table__).columns
    }
    assert "purpose" not in note_columns and "purpose" not in diagram_columns
    assert notebook_note_columns == {
        "name",
        "owner",
        "title",
        "content",
        "summary",
        "created_at",
        "updated_at",
    }
    assert notebook_diagram_columns == {
        "name",
        "owner",
        "title",
        "scene",
        "created_at",
        "updated_at",
    }
    assert not {"tags", "project", "module", "todos"} & notebook_note_columns
    assert not {"project", "module", "todos"} & notebook_diagram_columns

    async with app.state.db.sessionmaker() as session:
        assert (
            await session.scalar(
                select(NotebookNote).where(NotebookNote.name == study_note["name"])
            )
            is not None
        )
        assert (
            await session.scalar(select(Note).where(Note.name == study_note["name"]))
            is None
        )
        assert (
            await session.scalar(
                select(NotebookDiagram).where(NotebookDiagram.name == study_diagram["name"])
            )
            is not None
        )
        assert (
            await session.scalar(
                select(Diagram).where(Diagram.name == study_diagram["name"])
            )
            is None
        )
        assert (
            await session.scalar(select(Note).where(Note.name == work_note["name"]))
            is not None
        )
        assert (
            await session.scalar(select(Diagram).where(Diagram.name == work_diagram["name"]))
            is not None
        )
