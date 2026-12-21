"""项目架构页：覆盖保存、列表、原文、删除与项目级联。"""

from tests.helpers import PREFIX, project_payload


async def create_project(client, title: str = "工作台") -> dict:
    response = await client.post(
        f"{PREFIX}/projects",
        json=project_payload(title=title, modules=["服务端", "前端"]),
    )
    assert response.status_code == 200
    return response.json()


def wiki_payload(**overrides) -> dict:
    payload = {
        "title": "总览：模块与外部依赖",
        "html": "<!doctype html><html><body><svg></svg></body></html>",
        "kind": "overview",
        "module": None,
        "summary": "覆盖服务端与前端；未覆盖部署脚本",
        "revision": "abcdef123456",
    }
    payload.update(overrides)
    return payload


async def test_save_and_list_wiki(client):
    project = await create_project(client)
    url = f"{PREFIX}/projects/{project['name']}/wiki/overview"

    first = await client.put(url, json=wiki_payload())
    assert first.status_code == 200
    assert first.json()["slug"] == "overview"
    assert first.json()["kind"] == "overview"

    # 同 slug 覆盖，不新增第二行
    again = await client.put(url, json=wiki_payload(title="总览：新版"))
    assert again.status_code == 200
    assert again.json()["title"] == "总览：新版"

    pages = (await client.get(f"{PREFIX}/projects/{project['name']}/wiki")).json()
    assert len(pages) == 1
    assert "html" not in pages[0]

    detail = (await client.get(url)).json()
    assert "<svg></svg>" in detail["html"]


async def test_wiki_raw_returns_html(client):
    project = await create_project(client)
    await client.put(
        f"{PREFIX}/projects/{project['name']}/wiki/overview", json=wiki_payload()
    )
    response = await client.get(
        f"{PREFIX}/projects/{project['name']}/wiki/overview/raw"
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "<svg></svg>" in response.text


async def test_wiki_requires_confirm_and_validates_slug(client):
    project = await create_project(client)
    await client.put(
        f"{PREFIX}/projects/{project['name']}/wiki/overview", json=wiki_payload()
    )

    missing = await client.delete(f"{PREFIX}/projects/{project['name']}/wiki/overview")
    assert missing.status_code == 400

    bad_slug = await client.put(
        f"{PREFIX}/projects/{project['name']}/wiki/Bad Slug", json=wiki_payload()
    )
    assert bad_slug.status_code == 400

    deleted = await client.delete(
        f"{PREFIX}/projects/{project['name']}/wiki/overview?confirm=true"
    )
    assert deleted.status_code == 204
    pages = (await client.get(f"{PREFIX}/projects/{project['name']}/wiki")).json()
    assert pages == []


async def test_wiki_pages_sorted_and_module_rename(client):
    project = await create_project(client)
    base = f"{PREFIX}/projects/{project['name']}/wiki"
    await client.put(f"{base}/module-server", json=wiki_payload(
        title="模块：服务端", kind="module", module="服务端"))
    await client.put(f"{base}/overview", json=wiki_payload())

    pages = (await client.get(base)).json()
    assert [page["slug"] for page in pages] == ["overview", "module-server"]

    renamed = await client.put(
        f"{PREFIX}/projects/{project['name']}/modules/rename",
        json={"from": "服务端", "to": "后端"},
    )
    assert renamed.status_code == 200
    page = (await client.get(f"{base}/module-server")).json()
    assert page["module"] == "后端"


async def test_wiki_project_isolation_and_delete(client):
    project = await create_project(client, "项目A")
    base = f"{PREFIX}/projects/{project['name']}/wiki"
    await client.put(f"{base}/overview", json=wiki_payload())

    other = await create_project(client, "项目B")
    other_pages = (await client.get(f"{PREFIX}/projects/{other['name']}/wiki")).json()
    assert other_pages == []

    # 删除项目会带走架构页
    await client.delete(f"{PREFIX}/projects/{project['name']}?confirm=true")
    missing = await client.get(base)
    assert missing.status_code == 404
