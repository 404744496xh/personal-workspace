from tests.helpers import PREFIX, diagram_payload, note_payload


async def _tree(client):
    response = await client.get(f"{PREFIX}/notebook/tree")
    assert response.status_code == 200
    return response.json()


async def test_tree_lists_existing_notes_and_diagrams_at_root(client):
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study", title="会议纪要"))).json()
    diagram = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(purpose="study", title="排课流程"))
    ).json()

    tree = await _tree(client)
    assert tree["folders"] == []
    items = {(item["kind"], item["name"]): item for item in tree["items"]}
    assert items[("note", note["name"])]["title"] == "会议纪要"
    assert items[("note", note["name"])]["folderId"] is None
    assert items[("diagram", diagram["name"])]["title"] == "排课流程"
    assert "excerpt" in items[("note", note["name"])]


async def test_folder_create_nested_rename_and_move(client):
    folder = (
        await client.post(f"{PREFIX}/notebook/folders", json={"title": "个人工作台"})
    ).json()
    child = (
        await client.post(
            f"{PREFIX}/notebook/folders",
            json={"title": "设计", "parentId": folder["id"]},
        )
    ).json()
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study", title="改版方案"))).json()

    moved = await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": child["id"]}
    )
    assert moved.status_code == 200
    assert moved.json()["folderId"] == child["id"]

    tree = await _tree(client)
    assert {f["id"]: f for f in tree["folders"]}[child["id"]]["parentId"] == folder["id"]
    assert {i["name"]: i for i in tree["items"]}[note["name"]]["folderId"] == child["id"]

    renamed = await client.put(
        f"{PREFIX}/notebook/folders/{child['id']}", json={"title": "交互设计"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "交互设计"

    # 拖到根目录：清掉归属记录
    root_move = await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": None}
    )
    assert root_move.status_code == 200
    assert root_move.json()["folderId"] is None
    tree = await _tree(client)
    assert {i["name"]: i for i in tree["items"]}[note["name"]]["folderId"] is None


async def test_folder_move_rejects_cycles_and_duplicate_siblings(client):
    parent = (await client.post(f"{PREFIX}/notebook/folders", json={"title": "父"})).json()
    child = (
        await client.post(
            f"{PREFIX}/notebook/folders",
            json={"title": "子", "parentId": parent["id"]},
        )
    ).json()

    to_self = await client.put(
        f"{PREFIX}/notebook/folders/{parent['id']}", json={"parentId": parent["id"]}
    )
    assert to_self.status_code == 400

    to_child = await client.put(
        f"{PREFIX}/notebook/folders/{parent['id']}", json={"parentId": child["id"]}
    )
    assert to_child.status_code == 400
    assert "子文件夹" in to_child.json()["error"]["message"]

    duplicate = await client.post(
        f"{PREFIX}/notebook/folders", json={"title": "子", "parentId": parent["id"]}
    )
    assert duplicate.status_code == 400
    assert "同名" in duplicate.json()["error"]["message"]

    # 同级同名只比较同一父目录
    root_dup = await client.post(f"{PREFIX}/notebook/folders", json={"title": "父"})
    assert root_dup.status_code == 400
    root_other = await client.post(f"{PREFIX}/notebook/folders", json={"title": "子"})
    assert root_other.status_code == 200


async def test_delete_folder_moves_items_up_and_requires_confirm(client):
    parent = (await client.post(f"{PREFIX}/notebook/folders", json={"title": "父"})).json()
    child = (
        await client.post(
            f"{PREFIX}/notebook/folders",
            json={"title": "子", "parentId": parent["id"]},
        )
    ).json()
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study", title="笔记"))).json()
    diagram = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(purpose="study", title="图"))
    ).json()
    await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": child["id"]}
    )
    await client.put(
        f"{PREFIX}/notebook/items/diagram/{diagram['name']}",
        json={"folderId": child["id"]},
    )

    no_confirm = await client.delete(f"{PREFIX}/notebook/folders/{child['id']}")
    assert no_confirm.status_code == 400

    deleted = await client.delete(
        f"{PREFIX}/notebook/folders/{child['id']}", params={"confirm": "true"}
    )
    assert deleted.status_code == 204
    tree = await _tree(client)
    assert [f["id"] for f in tree["folders"]] == [parent["id"]]
    folder_of = {i["name"]: i["folderId"] for i in tree["items"]}
    assert folder_of[note["name"]] == parent["id"]
    assert folder_of[diagram["name"]] == parent["id"]

    # 父目录本身被删时，内容回到根目录
    deleted_parent = await client.delete(
        f"{PREFIX}/notebook/folders/{parent['id']}", params={"confirm": "true"}
    )
    assert deleted_parent.status_code == 204
    tree = await _tree(client)
    assert tree["folders"] == []
    assert all(item["folderId"] is None for item in tree["items"])


async def test_move_item_validates_kind_name_and_folder(client):
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study"))).json()
    missing = await client.put(
        f"{PREFIX}/notebook/items/note/missing", json={"folderId": None}
    )
    assert missing.status_code == 404
    bad_kind = await client.put(
        f"{PREFIX}/notebook/items/folder/x", json={"folderId": None}
    )
    assert bad_kind.status_code == 400
    bad_folder = await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": "nope"}
    )
    assert bad_folder.status_code == 400
    assert "上级文件夹不存在" in bad_folder.json()["error"]["message"]


async def test_deleting_note_and_diagram_cleans_placement(client):
    folder = (await client.post(f"{PREFIX}/notebook/folders", json={"title": "回收"})).json()
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study"))).json()
    diagram = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(purpose="study"))
    ).json()
    await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": folder["id"]}
    )
    await client.put(
        f"{PREFIX}/notebook/items/diagram/{diagram['name']}", json={"folderId": folder["id"]}
    )
    await client.delete(f"{PREFIX}/notes/{note['name']}", params={"confirm": "true"})
    await client.delete(f"{PREFIX}/diagrams/{diagram['name']}", params={"confirm": "true"})

    # 重建同名记录不会带着旧归属；树里只剩下文件夹
    tree = await _tree(client)
    assert tree["items"] == []
    recreated = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study"))).json()
    assert recreated["name"] != note["name"]


async def test_unauthenticated_tree_is_rejected(anon_client):
    assert (await anon_client.get(f"{PREFIX}/notebook/tree")).status_code == 401


async def test_notebook_tree_roundtrips_through_backup(client):
    parent = (await client.post(f"{PREFIX}/notebook/folders", json={"title": "工作台"})).json()
    child = (
        await client.post(
            f"{PREFIX}/notebook/folders",
            json={"title": "设计", "parentId": parent["id"]},
        )
    ).json()
    note = (await client.post(f"{PREFIX}/notes", json=note_payload(purpose="study", title="改版方案"))).json()
    diagram = (
        await client.post(f"{PREFIX}/diagrams", json=diagram_payload(purpose="study", title="布局草图"))
    ).json()
    await client.put(
        f"{PREFIX}/notebook/items/note/{note['name']}", json={"folderId": child["id"]}
    )
    await client.put(
        f"{PREFIX}/notebook/items/diagram/{diagram['name']}", json={"folderId": child["id"]}
    )

    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200

    tree = await _tree(client)
    by_title = {folder["title"]: folder for folder in tree["folders"]}
    assert set(by_title) == {"工作台", "设计"}
    assert by_title["设计"]["parentId"] == by_title["工作台"]["id"]
    items = {item["title"]: item for item in tree["items"]}
    # 导入后文档/图换了新 name，但归属仍指向重建后的文件夹
    assert items["改版方案"]["name"] != note["name"]
    assert items["改版方案"]["folderId"] == by_title["设计"]["id"]
    assert items["布局草图"]["folderId"] == by_title["设计"]["id"]
