import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from app.modules.apis import executor
from app.modules.apis import service as api_service
from app.modules.apis.schemas import KeyValueItem
from app.modules.apis.swagger import parse_swagger
from tests.helpers import PREFIX, project_payload


def api_payload(**overrides):
    payload = {
        "title": "用户列表",
        "project": None,
        "method": "GET",
        "url": "https://example.com/api/users",
        "params": [{"key": "page", "value": "1", "enabled": True}],
        "headers": [{"key": "Accept", "value": "application/json", "enabled": True}],
        "bodyType": "none",
        "body": "",
    }
    payload.update(overrides)
    return payload


async def test_project_environments_defaults_and_update(client):
    created = await client.post(f"{PREFIX}/projects", json={"title": "环境项目"})
    assert created.status_code == 200
    environments = created.json()["environments"]
    assert [item["name"] for item in environments] == ["开发环境", "测试环境", "生产环境"]
    assert all(item["url"] == "" for item in environments)
    assert all(item["auth"]["type"] == "none" for item in environments)

    name = created.json()["name"]
    auto_login = {
        "enabled": True,
        "loginUrl": "/api/users/login/",
        "loginBody": '{"username":"{{username}}","password":"{{password}}"}',
        "tokenPath": "access",
        "refreshUrl": "/api/token/refresh/",
        "refreshBody": '{"refresh":"{{refreshToken}}"}',
        "refreshTokenPath": "refresh",
    }
    updated = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "variables": [{"key": "username", "value": "admin"}],
                    "auth": {"type": "bearer", "autoLogin": auto_login},
                },
                {"name": "测试环境", "url": "https://test.example.com"},
                {"name": "生产环境", "url": "https://prod.example.com"},
                {"name": "预发", "url": "https://pre.example.com"},
            ],
        },
    )
    assert updated.status_code == 200
    first_env = updated.json()["environments"][0]
    assert first_env["name"] == "开发环境"
    assert first_env["url"] == "http://localhost:8080"
    assert first_env["variables"] == [{"key": "username", "value": "admin"}]
    assert first_env["auth"] == {
        "type": "bearer",
        "token": "",
        "username": "",
        "password": "",
        "key": "",
        "value": "",
        "location": "header",
        "autoLogin": auto_login,
    }
    assert updated.json()["environments"][1]["auth"]["type"] == "none"
    assert len(updated.json()["environments"]) == 4

    duplicate = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [
                {"name": "开发环境", "url": "http://localhost:8080"},
                {"name": "开发环境", "url": "http://localhost:8081"},
            ],
        },
    )
    assert duplicate.status_code == 400
    bad_url = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [{"name": "开发环境", "url": "localhost:8080"}],
        },
    )
    assert bad_url.status_code == 400
    bad_auth_type = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "auth": {"type": "basic", "autoLogin": auto_login},
                }
            ],
        },
    )
    assert bad_auth_type.status_code == 400
    missing_login = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "auth": {"type": "bearer", "autoLogin": {"enabled": True}},
                }
            ],
        },
    )
    assert missing_login.status_code == 400
    bad_login_url = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "环境项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "auth": {
                        "type": "bearer",
                        "autoLogin": {"enabled": True, "loginUrl": "users/login"},
                    },
                }
            ],
        },
    )
    assert bad_login_url.status_code == 400


async def test_api_request_crud_and_filters(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload(modules=["后端"]))
    ).json()

    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            title="  登录接口  ",
            project=project["name"],
            method="post",
            url="  https://example.com/api/login  ",
            params=[
                {"key": " page ", "value": "1", "enabled": True},
                {"key": "debug", "value": "1", "enabled": False},
                {"key": " ", "value": "", "enabled": True},
            ],
            headers=[
                {"key": "Content-Type", "value": "application/json", "enabled": True}
            ],
            bodyType="JSON",
            body='{"username":"demo"}',
        ),
    )
    assert created.status_code == 200
    body = created.json()
    assert body["title"] == "登录接口"
    assert body["project"] == project["name"]
    assert body["method"] == "POST"
    assert body["url"] == "https://example.com/api/login"
    assert body["bodyType"] == "json"
    assert body["params"] == [
        {"key": "page", "value": "1", "enabled": True, "description": ""},
        {"key": "debug", "value": "1", "enabled": False, "description": ""},
    ]
    assert body["updatedAt"].endswith("Z")
    assert body["sourceOrder"] is None
    name = body["name"]

    listed = (await client.get(f"{PREFIX}/apis")).json()
    assert len(listed) == 1
    assert listed[0]["method"] == "POST"
    assert "params" not in listed[0]

    by_project = (
        await client.get(f"{PREFIX}/apis", params={"project": project["name"]})
    ).json()
    assert len(by_project) == 1
    by_keyword = (
        await client.get(f"{PREFIX}/apis", params={"keyword": "login"})
    ).json()
    assert len(by_keyword) == 1
    assert (await client.get(f"{PREFIX}/apis", params={"keyword": "missing"})).json() == []

    detail = (await client.get(f"{PREFIX}/apis/{name}")).json()
    assert detail["body"] == '{"username":"demo"}'
    assert detail["headers"] == [
        {
            "key": "Content-Type",
            "value": "application/json",
            "enabled": True,
            "description": "",
        }
    ]

    updated = await client.put(
        f"{PREFIX}/apis/{name}",
        json=api_payload(
            title="用户列表",
            project=project["name"],
            method="GET",
            url="https://example.com/api/users?page=1",
            params=[],
            headers=[],
            bodyType="none",
            body="",
        ),
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "用户列表"
    assert updated.json()["params"] == []

    assert (await client.delete(f"{PREFIX}/apis/{name}")).status_code == 400
    assert (
        await client.delete(f"{PREFIX}/apis/{name}", params={"confirm": "true"})
    ).status_code == 204
    assert (await client.get(f"{PREFIX}/apis/{name}")).status_code == 404


async def test_swagger_path_preserves_trailing_slash():
    doc = {
        "swagger": "2.0",
        "basePath": "/api",
        "paths": {
            "/users/": {"get": {"summary": "用户列表"}},
            "/users/{id}": {"get": {"summary": "用户详情"}},
        },
    }
    by_title = {item.title: item.path for item in parse_swagger(doc)}
    assert by_title["用户列表"] == "/api/users/"
    assert by_title["用户详情"] == "/api/users/{id}"


async def test_api_request_validation(client):
    bad_method = await client.post(f"{PREFIX}/apis", json=api_payload(method="TRACE"))
    assert bad_method.status_code == 400
    bad_body_type = await client.post(
        f"{PREFIX}/apis", json=api_payload(bodyType="form")
    )
    assert bad_body_type.status_code == 400
    missing_project = await client.post(
        f"{PREFIX}/apis", json=api_payload(project="missing")
    )
    assert missing_project.status_code == 404


class _EchoHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002
        return

    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(length) if length else b""
        parts = urlsplit(self.path)
        if parts.path == "/swagger.json":
            swagger = json.dumps(
                {
                    "openapi": "3.0.0",
                    "paths": {"/ping": {"get": {"summary": "远程 Ping"}}},
                },
                ensure_ascii=False,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(swagger)))
            self.end_headers()
            self.wfile.write(swagger)
            return
        if parts.path == "/large":
            payload = b"x" * 500
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if parts.path == "/binary":
            payload = bytes([0, 1, 2, 255, 254, 10])
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if parts.path == "/excel":
            payload = b"PK\x03\x04\x14\x00\x00\x00\x08" + bytes(range(16))
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            self.send_header(
                "Content-Disposition",
                "attachment; filename=\"fallback.xlsx\"; "
                "filename*=UTF-8''%E5%9F%B9%E8%AE%AD%E8%AE%B0%E5%BD%95.xlsx",
            )
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        response = json.dumps(
            {
                "method": self.command,
                "path": parts.path,
                "query": parse_qs(parts.query, keep_blank_values=True),
                "headers": {key.lower(): value for key, value in self.headers.items()},
                "body": raw_body.decode("utf-8", errors="replace"),
            }
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Echo", "1")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle


@pytest.fixture
def echo_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _EchoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


async def test_send_api_request_proxy(client, echo_server, monkeypatch):
    sent = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/echo?existing=1",
            "params": [
                {"key": "page", "value": "2", "enabled": True},
                {"key": "skip", "value": "yes", "enabled": False},
            ],
            "headers": [
                {"key": "Authorization", "value": "Bearer token", "enabled": True},
                {"key": "X-Disabled", "value": "no", "enabled": False},
            ],
            "bodyType": "none",
            "body": "",
        },
    )
    assert sent.status_code == 200
    body = sent.json()
    assert body["statusCode"] == 200
    assert body["statusText"] == "OK"
    assert body["truncated"] is False
    assert body["durationMs"] >= 0
    assert body["url"].startswith(echo_server)
    assert any(
        item["key"].lower() == "x-echo" and item["value"] == "1"
        for item in body["headers"]
    )
    echoed = json.loads(body["body"])
    assert echoed["method"] == "GET"
    assert echoed["path"] == "/echo"
    assert echoed["query"] == {"existing": ["1"], "page": ["2"]}
    assert echoed["headers"]["authorization"] == "Bearer token"
    assert "x-disabled" not in echoed["headers"]
    assert "cookie" not in echoed["headers"]

    posted = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "POST",
            "url": f"{echo_server}/items",
            "params": [],
            "headers": [],
            "bodyType": "json",
            "body": '{"name":"demo"}',
        },
    )
    assert posted.status_code == 200
    echoed_post = json.loads(posted.json()["body"])
    assert echoed_post["method"] == "POST"
    assert echoed_post["headers"]["content-type"] == "application/json"
    assert echoed_post["body"] == '{"name":"demo"}'

    monkeypatch.setattr(executor, "MAX_RESPONSE_BYTES", 32)
    truncated = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/large",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert truncated.status_code == 200
    assert truncated.json()["truncated"] is True
    assert truncated.json()["sizeBytes"] == 32
    assert truncated.json()["body"] == "x" * 32


async def test_send_api_request_path_params_and_persist(client, echo_server):
    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            url=f"{echo_server}/items/{{id}}/detail",
            params=[
                {"key": "id", "value": "42", "enabled": True, "location": "path"},
                {"key": "page", "value": "2", "enabled": True},
            ],
        ),
    )
    assert created.status_code == 200
    detail = (await client.get(f"{PREFIX}/apis/{created.json()['name']}")).json()
    assert detail["params"] == [
        {
            "key": "id",
            "value": "42",
            "enabled": True,
            "description": "",
            "location": "path",
        },
        {
            "key": "page",
            "value": "2",
            "enabled": True,
            "description": "",
        },
    ]

    sent = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/items/{{id}}/detail",
            "params": detail["params"],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert sent.status_code == 200
    echoed = json.loads(sent.json()["body"])
    assert echoed["path"] == "/items/42/detail"
    assert echoed["query"] == {"page": ["2"]}

    encoded = executor.build_url(
        "https://example.com/items/{id}/detail?keep=1",
        [
            KeyValueItem(key="id", value="a/b", enabled=True, location="path"),
            KeyValueItem(key="page", value="2", enabled=True),
        ],
    )
    assert encoded == "https://example.com/items/a%2Fb/detail?keep=1&page=2"

    missing = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/items/{{id}}/detail",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert missing.status_code == 400
    assert "缺少路径参数：id" in missing.json()["error"]["message"]


async def test_backup_roundtrip_keeps_api_requests(client):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                modules=["后端"],
                environments=[
                    {
                        "name": "开发环境",
                        "url": "https://dev.example.com",
                        "variables": [{"key": "token", "value": "dev-token"}],
                        "auth": {
                            "type": "bearer",
                            "autoLogin": {
                                "enabled": True,
                                "loginUrl": "/api/users/login/",
                                "loginBody": '{"username":"{{username}}"}',
                                "tokenPath": "access",
                            },
                        },
                    },
                    {"name": "测试环境", "url": "https://test.example.com"},
                ],
            ),
        )
    ).json()
    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            title="登录接口",
            project=project["name"],
            groupName="登录",
            environment="开发环境",
            method="POST",
            url="https://example.com/api/login",
            params=[{"key": "page", "value": "1", "enabled": True, "description": "页码"}],
            headers=[
                {
                    "key": "Authorization",
                    "value": "Bearer t",
                    "enabled": True,
                    "description": "登录凭证",
                }
            ],
            bodyType="json",
            body='{"username":"demo"}',
            formFields=[
                {
                    "key": "file",
                    "value": "avatar.png",
                    "enabled": True,
                    "kind": "file",
                    "description": "头像文件",
                },
                {
                    "key": "note",
                    "value": "demo",
                    "enabled": False,
                    "kind": "text",
                    "description": "备注",
                },
            ],
            docs={
                "description": "登录接口文档",
                "parameters": [],
                "body": None,
                "responses": [],
            },
            auth={
                "type": "bearer",
                "token": "{{token}}",
                "location": "header",
            },
        ),
    )
    assert created.status_code == 200

    export = await client.get(f"{PREFIX}/backup")
    assert export.status_code == 200
    imported = await client.post(
        f"{PREFIX}/backup",
        params={"replace": "true"},
        files={"file": ("backup.zip", export.content, "application/zip")},
    )
    assert imported.status_code == 200
    assert imported.json()["apiRequests"] == 1

    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert projects[0]["environments"][0]["variables"] == [
        {"key": "token", "value": "dev-token"}
    ]
    assert projects[0]["environments"][0]["auth"]["type"] == "bearer"
    assert projects[0]["environments"][0]["auth"]["autoLogin"] == {
        "enabled": True,
        "loginUrl": "/api/users/login/",
        "loginBody": '{"username":"{{username}}"}',
        "tokenPath": "access",
        "refreshUrl": "",
        "refreshBody": '{"refresh":"{{refreshToken}}"}',
        "refreshTokenPath": "refresh",
    }
    listed = (await client.get(f"{PREFIX}/apis")).json()
    assert len(listed) == 1
    assert listed[0]["title"] == "登录接口"
    assert listed[0]["groupName"] == "登录"
    detail = (await client.get(f"{PREFIX}/apis/{listed[0]['name']}")).json()
    assert detail["project"] == projects[0]["name"]
    assert detail["environment"] == "开发环境"
    assert detail["method"] == "POST"
    assert detail["bodyType"] == "json"
    assert detail["body"] == '{"username":"demo"}'
    assert detail["params"] == [
        {"key": "page", "value": "1", "enabled": True, "description": "页码"}
    ]
    assert detail["headers"][0]["value"] == "Bearer t"
    assert detail["headers"][0]["description"] == "登录凭证"
    assert detail["formFields"] == [
        {
            "key": "file",
            "value": "avatar.png",
            "enabled": True,
            "kind": "file",
            "description": "头像文件",
        },
        {
            "key": "note",
            "value": "demo",
            "enabled": False,
            "kind": "text",
            "description": "备注",
        },
    ]
    assert detail["docs"]["description"] == "登录接口文档"
    assert detail["auth"]["type"] == "bearer"
    assert detail["auth"]["token"] == "{{token}}"
    assert detail["auth"]["location"] == "header"


async def test_project_swagger_url_persists(client):
    created = await client.post(f"{PREFIX}/projects", json={"title": "Swagger 地址项目"})
    assert created.status_code == 200
    assert created.json()["swaggerUrl"] is None
    name = created.json()["name"]

    updated = await client.put(
        f"{PREFIX}/projects/{name}",
        json={"title": "Swagger 地址项目", "swaggerUrl": " /swagger/?format=openapi "},
    )
    assert updated.status_code == 200
    assert updated.json()["swaggerUrl"] == "/swagger/?format=openapi"
    listed = (await client.get(f"{PREFIX}/projects")).json()
    assert next(item for item in listed if item["name"] == name)["swaggerUrl"] == "/swagger/?format=openapi"

    bad = await client.put(
        f"{PREFIX}/projects/{name}",
        json={"title": "Swagger 地址项目", "swaggerUrl": "swagger.json"},
    )
    assert bad.status_code == 400

    cleared = await client.put(
        f"{PREFIX}/projects/{name}",
        json={"title": "Swagger 地址项目", "swaggerUrl": ""},
    )
    assert cleared.status_code == 200
    assert cleared.json()["swaggerUrl"] is None


def swagger_doc() -> dict:
    return {
        "openapi": "3.0.0",
        "servers": [{"url": "https://api.example.com/api/v1"}],
        "paths": {
            "/users/{id}": {
                "get": {
                    "summary": "查询用户",
                    "description": "按 ID 查询用户详情",
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "description": "用户 ID",
                            "schema": {"type": "string"},
                        },
                        {
                            "name": "page",
                            "in": "query",
                            "required": True,
                            "description": "页码",
                            "schema": {"type": "integer", "default": 1},
                        },
                        {
                            "name": "verbose",
                            "in": "query",
                            "required": False,
                            "description": "是否返回详情",
                            "schema": {"type": "boolean", "default": False},
                        },
                        {
                            "name": "X-Trace",
                            "in": "header",
                            "required": True,
                            "description": "链路追踪 ID",
                            "example": "abc",
                        },
                    ],
                    "responses": {
                        "200": {
                            "description": "查询成功",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/User"}
                                }
                            },
                        }
                    },
                }
            },
            "/users": {
                "post": {
                    "summary": "创建用户",
                    "description": "创建一个新用户",
                    "requestBody": {
                        "description": "用户信息",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/User"}
                            }
                        },
                    },
                    "responses": {"201": {"description": "创建成功"}},
                }
            },
        },
        "components": {
            "schemas": {
                "User": {
                    "type": "object",
                    "required": ["name"],
                    "properties": {
                        "name": {"type": "string", "description": "用户名"},
                        "age": {
                            "type": "integer",
                            "description": "年龄",
                            "default": 18,
                        },
                        "active": {"type": "boolean"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                }
            }
        },
    }


async def test_swagger_import_and_sync(client):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json={
                "title": "Swagger 项目",
                "environments": [
                    {"name": "开发环境", "url": "http://localhost:8080"},
                    {"name": "测试环境", "url": "https://test.example.com"},
                ],
            },
        )
    ).json()
    project_name = project["name"]
    imported = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(swagger_doc(), ensure_ascii=False),
            "sync": True,
        },
    )
    assert imported.status_code == 200
    imported_payload = imported.json()
    assert {
        key: value
        for key, value in imported_payload.items()
        if key not in ("createdNames", "updatedNames", "removedNames")
    } == {
        "sourceUrl": None,
        "total": 2,
        "created": 2,
        "updated": 0,
        "skipped": 0,
        "removed": 0,
    }
    assert imported_payload["updatedNames"] == []
    assert imported_payload["removedNames"] == []
    assert len(imported_payload["createdNames"]) == 2

    listed = (
        await client.get(f"{PREFIX}/apis", params={"project": project_name})
    ).json()
    assert len(listed) == 2
    assert set(imported_payload["createdNames"]) == {item["name"] for item in listed}
    assert all(item["source"] == "SWAGGER" for item in listed)
    assert all(item["environment"] == "开发环境" for item in listed)
    get_item = next(item for item in listed if item["method"] == "GET")
    post_item = next(item for item in listed if item["method"] == "POST")
    get_detail = (await client.get(f"{PREFIX}/apis/{get_item['name']}")).json()
    assert get_detail["sourceOrder"] == 0
    assert get_detail["url"] == "/api/v1/users/{id}"
    assert get_detail["auth"]["type"] == "environment"
    assert get_detail["params"] == [
        {
            "key": "page",
            "value": "1",
            "enabled": True,
            "description": "页码",
        },
        {
            "key": "verbose",
            "value": "false",
            "enabled": False,
            "description": "是否返回详情",
        },
    ]
    assert get_detail["headers"] == [
        {
            "key": "X-Trace",
            "value": "abc",
            "enabled": True,
            "description": "链路追踪 ID",
        }
    ]
    docs = get_detail["docs"]
    assert docs["description"] == "按 ID 查询用户详情"
    assert docs["parameters"][0] == {
        "name": "id",
        "location": "path",
        "type": "string",
        "required": True,
        "description": "用户 ID",
        "default": "",
        "enum": [],
        "example": "",
    }
    assert docs["parameters"][1]["name"] == "page"
    assert docs["parameters"][1]["default"] == "1"
    assert docs["parameters"][1]["description"] == "页码"
    assert docs["responses"][0]["status"] == "200"
    assert docs["responses"][0]["description"] == "查询成功"
    response_name_field = next(
        field for field in docs["responses"][0]["fields"] if field["name"] == "name"
    )
    assert response_name_field["required"] is True
    assert response_name_field["description"] == "用户名"
    post_detail = (await client.get(f"{PREFIX}/apis/{post_item['name']}")).json()
    assert post_detail["sourceOrder"] == 1
    assert post_detail["url"] == "/api/v1/users"
    assert post_detail["bodyType"] == "json"
    assert json.loads(post_detail["body"]) == {
        "name": "",
        "age": 18,
        "active": False,
        "tags": [],
    }
    post_docs = post_detail["docs"]
    assert post_docs["description"] == "创建一个新用户"
    assert post_docs["body"]["contentType"] == "application/json"
    assert post_docs["body"]["description"] == "用户信息"
    fields = {item["name"]: item for item in post_docs["body"]["fields"]}
    assert fields["name"]["required"] is True
    assert fields["name"]["description"] == "用户名"
    assert fields["age"]["default"] == "18"
    assert fields["tags"]["type"] == "array<string>"
    assert post_docs["responses"][0]["status"] == "201"
    assert post_docs["responses"][0]["description"] == "创建成功"

    # 手动选择的测试环境在同步时保留；标题等规格字段随新文档更新
    await client.put(
        f"{PREFIX}/apis/{get_item['name']}",
        json={
            "title": "查询用户",
            "project": project_name,
            "environment": "测试环境",
            "method": "GET",
            "url": get_detail["url"],
            "params": get_detail["params"],
            "headers": get_detail["headers"],
            "bodyType": "none",
            "body": "",
        },
    )
    updated_doc = swagger_doc()
    updated_doc["paths"]["/users/{id}"]["get"]["summary"] = "查询用户详情"
    updated_doc["paths"]["/users/{id}"]["get"]["description"] = "新的接口说明"
    synced = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(updated_doc, ensure_ascii=False),
            "sync": True,
        },
    )
    assert synced.status_code == 200
    assert synced.json()["created"] == 0
    # 只有内容真正变化的接口才计为更新并刷新 updatedAt，未变化计入跳过
    assert synced.json()["updated"] == 1
    assert synced.json()["skipped"] == 1
    assert synced.json()["updatedNames"] == [get_item["name"]]
    assert synced.json()["createdNames"] == []
    get_after = (await client.get(f"{PREFIX}/apis/{get_item['name']}")).json()
    assert get_after["title"] == "查询用户详情"
    assert get_after["environment"] == "测试环境"
    assert get_after["docs"]["description"] == "新的接口说明"
    listed_after_sync = (
        await client.get(f"{PREFIX}/apis", params={"project": project_name})
    ).json()
    assert listed_after_sync[0]["name"] == get_item["name"]

    # 旧客户端 / MCP 整体替换列表时不带说明，按 key 保留已有参数说明
    kept = await client.put(
        f"{PREFIX}/apis/{get_item['name']}",
        json={
            "title": "查询用户详情",
            "project": project_name,
            "environment": "测试环境",
            "method": "GET",
            "url": get_after["url"],
            "params": [
                {"key": item["key"], "value": item["value"], "enabled": item["enabled"]}
                for item in get_after["params"]
            ],
            "headers": [
                {"key": item["key"], "value": item["value"], "enabled": item["enabled"]}
                for item in get_after["headers"]
            ],
            "bodyType": "none",
            "body": "",
        },
    )
    assert kept.status_code == 200
    kept_detail = kept.json()
    assert kept_detail["params"][0]["description"] == "页码"
    assert kept_detail["headers"][0]["description"] == "链路追踪 ID"
    assert kept_detail["docs"]["description"] == "新的接口说明"

    skipped = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(updated_doc, ensure_ascii=False),
            "sync": False,
        },
    )
    assert skipped.status_code == 200
    assert skipped.json()["skipped"] == 2
    assert skipped.json()["created"] == 0

    unchanged = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(updated_doc, ensure_ascii=False),
            "sync": True,
        },
    )
    assert unchanged.status_code == 200
    assert unchanged.json()["updated"] == 0
    assert unchanged.json()["skipped"] == 2
    assert unchanged.json()["created"] == 0
    assert unchanged.json()["updatedNames"] == []
    assert unchanged.json()["createdNames"] == []
    assert unchanged.json()["removed"] == 0

    # 手动创建的请求不受 Swagger 同步清理影响
    manual = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(project=project_name, title="手动创建的请求", url="https://example.com/manual"),
    )
    assert manual.status_code == 200
    manual_name = manual.json()["name"]

    # 文档中已删除的接口：sync=false 不删除，sync=true 删除
    reduced_doc = json.loads(json.dumps(updated_doc))
    reduced_doc["paths"].pop("/users")
    no_delete = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(reduced_doc, ensure_ascii=False),
            "sync": False,
        },
    )
    assert no_delete.status_code == 200
    assert no_delete.json()["removed"] == 0
    assert no_delete.json()["removedNames"] == []
    still_listed = (
        await client.get(f"{PREFIX}/apis", params={"project": project_name})
    ).json()
    assert {item["name"] for item in still_listed} == {get_item["name"], post_item["name"], manual_name}

    removed = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "content": json.dumps(reduced_doc, ensure_ascii=False),
            "sync": True,
        },
    )
    assert removed.status_code == 200
    assert removed.json()["removed"] == 1
    assert removed.json()["removedNames"] == [post_item["name"]]
    assert removed.json()["created"] == 0
    assert removed.json()["skipped"] == 1
    after_remove = (
        await client.get(f"{PREFIX}/apis", params={"project": project_name})
    ).json()
    assert {item["name"] for item in after_remove} == {get_item["name"], manual_name}


async def test_swagger_import_source_order(client):
    project = (await client.post(f"{PREFIX}/projects", json={"title": "顺序项目"})).json()
    project_name = project["name"]

    def path_item(summary: str) -> dict:
        return {"get": {"summary": summary, "responses": {"200": {"description": "ok"}}}}

    doc = {
        "openapi": "3.0.0",
        "paths": {
            "/first": path_item("第一个"),
            "/second": path_item("第二个"),
            "/third": path_item("第三个"),
        },
    }
    first_import = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": json.dumps(doc), "sync": True},
    )
    assert first_import.status_code == 200
    listed = (await client.get(f"{PREFIX}/apis", params={"project": project_name})).json()
    assert {item["title"]: item["sourceOrder"] for item in listed} == {
        "第一个": 0,
        "第二个": 1,
        "第三个": 2,
    }

    reordered = {
        "openapi": "3.0.0",
        "paths": {
            "/third": path_item("第三个"),
            "/first": path_item("第一个"),
            "/second": path_item("第二个"),
        },
    }
    synced = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": json.dumps(reordered), "sync": False},
    )
    assert synced.status_code == 200
    still = (await client.get(f"{PREFIX}/apis", params={"project": project_name})).json()
    assert {item["title"]: item["sourceOrder"] for item in still} == {
        "第一个": 0,
        "第二个": 1,
        "第三个": 2,
    }

    synced = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": json.dumps(reordered), "sync": True},
    )
    assert synced.status_code == 200
    assert synced.json()["updated"] == 0
    assert synced.json()["created"] == 0
    assert synced.json()["skipped"] == 3
    updated = (await client.get(f"{PREFIX}/apis", params={"project": project_name})).json()
    assert {item["title"]: item["sourceOrder"] for item in updated} == {
        "第三个": 0,
        "第一个": 1,
        "第二个": 2,
    }


async def test_swagger_import_validation_and_swagger2(client, echo_server):
    project = (await client.post(f"{PREFIX}/projects", json={"title": "Swagger2"})).json()
    project_name = project["name"]
    remote = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{echo_server}/swagger.json",
            "sync": True,
        },
    )
    assert remote.status_code == 200
    assert remote.json()["created"] == 1
    assert remote.json()["sourceUrl"] == f"{echo_server}/swagger.json"
    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert next(item for item in projects if item["name"] == project_name)["swaggerUrl"] == (
        f"{echo_server}/swagger.json"
    )
    remembered = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{echo_server}/swagger.json",
            "swaggerUrl": "/swagger.json",
            "sync": True,
        },
    )
    assert remembered.status_code == 200
    projects = (await client.get(f"{PREFIX}/projects")).json()
    assert next(item for item in projects if item["name"] == project_name)["swaggerUrl"] == (
        "/swagger.json"
    )
    listed = (await client.get(f"{PREFIX}/apis", params={"project": project_name})).json()
    assert len(listed) == 1
    remote_detail = (await client.get(f"{PREFIX}/apis/{listed[0]['name']}")).json()
    assert remote_detail["title"] == "远程 Ping"
    assert remote_detail["url"] == "/ping"

    doc = {
        "swagger": "2.0",
        "basePath": "/api",
        "paths": {
            "/ping": {
                "get": {
                    "summary": "Ping",
                    "description": "健康检查",
                    "parameters": [
                        {
                            "name": "msg",
                            "in": "query",
                            "required": False,
                            "type": "string",
                            "default": "hi",
                            "description": "要发送的消息",
                        }
                    ],
                    "responses": {"200": {"description": "pong"}},
                }
            }
        },
    }
    imported = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": json.dumps(doc), "sync": True},
    )
    assert imported.status_code == 200
    assert imported.json()["created"] == 1
    assert imported.json()["removed"] == 1
    listed = (await client.get(f"{PREFIX}/apis", params={"project": project_name})).json()
    assert len(listed) == 1
    swagger2 = next(item for item in listed if item["title"] == "Ping")
    detail = (await client.get(f"{PREFIX}/apis/{swagger2['name']}")).json()
    assert detail["url"] == "/api/ping"
    assert detail["params"] == [
        {
            "key": "msg",
            "value": "hi",
            "enabled": False,
            "description": "要发送的消息",
        }
    ]
    assert detail["docs"]["description"] == "健康检查"
    assert detail["docs"]["parameters"] == [
        {
            "name": "msg",
            "location": "query",
            "type": "string",
            "required": False,
            "description": "要发送的消息",
            "default": "hi",
            "enum": [],
            "example": "",
        }
    ]
    assert detail["docs"]["responses"] == [
        {
            "status": "200",
            "description": "pong",
            "contentType": "",
            "example": "",
            "fields": [],
        }
    ]

    missing = await client.post(
        f"{PREFIX}/apis/swagger/import", json={"project": project_name, "sync": True}
    )
    assert missing.status_code == 400
    bad_json = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": "not json"},
    )
    assert bad_json.status_code == 400
    empty = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": project_name, "content": '{"openapi":"3.0.0","paths":{}}'},
    )
    assert empty.status_code == 400
    missing_project = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={"project": "missing", "content": json.dumps(doc)},
    )
    assert missing_project.status_code == 404


async def test_send_api_request_validation(client, anon_client):
    assert (
        await anon_client.post(
            f"{PREFIX}/apis/send",
            json={"method": "GET", "url": "http://127.0.0.1:1/"},
        )
    ).status_code == 401
    invalid = await client.post(
        f"{PREFIX}/apis/send",
        json={"method": "GET", "url": "ftp://example.com/file"},
    )
    assert invalid.status_code == 400
    assert "http" in invalid.json()["error"]["message"]
    missing = await client.post(
        f"{PREFIX}/apis/send",
        json={"method": "GET", "url": "   "},
    )
    assert missing.status_code == 400


async def test_project_environment_variables_validation(client):
    created = await client.post(
        f"{PREFIX}/projects",
        json={
            "title": "变量项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "variables": [
                        {"key": " token ", "value": " dev-token "},
                        {"key": "tenant", "value": "1"},
                    ],
                }
            ],
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["environments"][0]["variables"] == [
        {"key": "token", "value": "dev-token"},
        {"key": "tenant", "value": "1"},
    ]
    name = body["name"]

    duplicate = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "变量项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "variables": [
                        {"key": "token", "value": "a"},
                        {"key": " token ", "value": "b"},
                    ],
                }
            ],
        },
    )
    assert duplicate.status_code == 400
    blank = await client.put(
        f"{PREFIX}/projects/{name}",
        json={
            "title": "变量项目",
            "environments": [
                {
                    "name": "开发环境",
                    "url": "http://localhost:8080",
                    "variables": [{"key": "   ", "value": "a"}],
                }
            ],
        },
    )
    assert blank.status_code == 400


async def test_api_request_group_form_fields_and_auth(client):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            title="上传附件",
            project=project["name"],
            groupName=" 用户 ",
            environment="开发环境",
            method="POST",
            url="/api/upload",
            bodyType="form-data",
            formFields=[
                {"key": "title", "value": "demo", "enabled": True, "kind": "text"},
                {"key": " file ", "value": "avatar.png", "enabled": True, "kind": "file"},
                {"key": "skip", "value": "1", "enabled": False, "kind": "text"},
            ],
            auth={
                "type": "api_key",
                "key": "X-API-Key",
                "value": "secret",
                "location": "query",
            },
        ),
    )
    assert created.status_code == 200
    body = created.json()
    assert body["groupName"] == "用户"
    assert body["environment"] == "开发环境"
    assert body["formFields"] == [
        {
            "key": "title",
            "value": "demo",
            "enabled": True,
            "kind": "text",
            "description": "",
        },
        {
            "key": "file",
            "value": "avatar.png",
            "enabled": True,
            "kind": "file",
            "description": "",
        },
        {
            "key": "skip",
            "value": "1",
            "enabled": False,
            "kind": "text",
            "description": "",
        },
    ]
    assert body["auth"] == {
        "type": "apiKey",
        "token": "",
        "username": "",
        "password": "",
        "key": "X-API-Key",
        "value": "secret",
        "location": "query",
    }

    by_group = (
        await client.get(f"{PREFIX}/apis", params={"keyword": "用户"})
    ).json()
    assert len(by_group) == 1
    assert by_group[0]["groupName"] == "用户"

    updated = await client.put(
        f"{PREFIX}/apis/{body['name']}",
        json=api_payload(
            title="无项目请求",
            project=None,
            groupName="应忽略",
            environment="开发环境",
            bodyType="none",
        ),
    )
    assert updated.status_code == 200
    assert updated.json()["groupName"] is None
    assert updated.json()["environment"] is None
    assert updated.json()["auth"]["type"] == "none"

    bad_auth = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(auth={"type": "digest"}),
    )
    assert bad_auth.status_code == 400
    bad_location = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            auth={"type": "apiKey", "key": "X-Key", "location": "body"}
        ),
    )
    assert bad_location.status_code == 400
    bad_field = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            bodyType="form-data",
            formFields=[{"key": "file", "value": "", "enabled": True, "kind": "binary"}],
        ),
    )
    assert bad_field.status_code == 400


async def test_send_form_data_binary_and_history(client, echo_server):
    project = (
        await client.post(f"{PREFIX}/projects", json=project_payload())
    ).json()
    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(
            title="上传附件",
            project=project["name"],
            groupName="上传",
            environment="开发环境",
            method="POST",
            url=f"{echo_server}/upload",
            bodyType="form-data",
            formFields=[
                {"key": "title", "value": "demo", "enabled": True, "kind": "text"},
                {"key": "file", "value": "", "enabled": True, "kind": "file"},
            ],
        ),
    )
    assert created.status_code == 200
    saved = created.json()
    snapshot = {
        "project": project["name"],
        "requestName": saved["name"],
        "title": saved["title"],
        "environment": "开发环境",
        "groupName": "上传",
        "method": "POST",
        "url": saved["url"],
        "params": [],
        "headers": saved["headers"],
        "bodyType": "form-data",
        "body": "",
        "formFields": saved["formFields"],
        "auth": saved["auth"],
    }
    file_content = b"hello file"
    sent = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "POST",
            "url": f"{echo_server}/upload",
            "params": [],
            "headers": [
                {"key": "Content-Type", "value": "application/json", "enabled": True}
            ],
            "bodyType": "form-data",
            "body": "",
            "formData": [
                {"key": "title", "value": "demo", "enabled": True},
                {"key": "skip", "value": "no", "enabled": False},
            ],
            "files": [
                {
                    "key": "file",
                    "filename": "note.txt",
                    "contentType": "text/plain",
                    "dataBase64": base64.b64encode(file_content).decode(),
                }
            ],
            "snapshot": snapshot,
        },
    )
    assert sent.status_code == 200
    response_body = sent.json()
    assert response_body["bodyBase64"] is None
    echoed = json.loads(response_body["body"])
    assert echoed["headers"]["content-type"].startswith(
        "multipart/form-data; boundary="
    )
    raw = echoed["body"]
    assert 'name="title"' in raw
    assert "demo" in raw
    assert 'filename="note.txt"' in raw
    assert "hello file" in raw
    assert 'name="skip"' not in raw

    history = (await client.get(f"{PREFIX}/apis/history")).json()
    assert len(history) == 1
    entry = history[0]
    assert entry["statusCode"] == 200
    assert entry["statusText"] == "OK"
    assert entry["project"] == project["name"]
    assert entry["requestName"] == saved["name"]
    assert entry["environment"] == "开发环境"
    assert entry["title"] == "上传附件"
    assert entry["error"] is None
    detail = (
        await client.get(f"{PREFIX}/apis/history/{entry['name']}")
    ).json()
    assert detail["snapshot"]["url"] == saved["url"]
    assert detail["snapshot"]["groupName"] == "上传"
    assert detail["snapshot"]["formFields"][1]["kind"] == "file"
    assert len(
        (
            await client.get(
                f"{PREFIX}/apis/history", params={"project": project["name"]}
            )
        ).json()
    ) == 1
    assert (
        await client.get(f"{PREFIX}/apis/history", params={"keyword": "上传"})
    ).json()[0]["name"] == entry["name"]

    binary = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/binary",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert binary.status_code == 200
    binary_body = binary.json()
    assert binary_body["body"] == ""
    assert binary_body["bodyBase64"] is not None
    assert base64.b64decode(binary_body["bodyBase64"]) == bytes(
        [0, 1, 2, 255, 254, 10]
    )
    assert binary_body["statusCode"] == 200

    excel = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/excel",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert excel.status_code == 200
    excel_body = excel.json()
    assert excel_body["body"] == ""
    assert base64.b64decode(excel_body["bodyBase64"]) == (
        b"PK\x03\x04\x14\x00\x00\x00\x08" + bytes(range(16))
    )
    excel_headers = {
        item["key"].lower(): item["value"] for item in excel_body["headers"]
    }
    assert excel_headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "filename*=UTF-8''" in excel_headers["content-disposition"]


def test_response_binary_text_detection():
    sheet = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert executor._is_text_body(sheet, b"PK\x03\x04") is False
    assert executor._is_text_body("application/vnd.ms-excel", b"abc") is False
    assert executor._is_text_body("application/octet-stream", b"abc") is False
    assert executor._is_text_body("application/x-unknown", b"abc\x00def") is False
    assert executor._is_text_body("application/x-unknown", b"plain utf-8") is True
    assert executor._is_text_body("text/csv; charset=gbk", "姓名".encode("gbk")) is True


async def test_send_skip_history_and_environment_auth(client, echo_server):
    created = await client.post(
        f"{PREFIX}/apis",
        json=api_payload(auth={"type": "environment"}),
    )
    assert created.status_code == 200
    assert created.json()["auth"]["type"] == "environment"

    sent = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": f"{echo_server}/echo",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
            "skipHistory": True,
        },
    )
    assert sent.status_code == 200
    assert (await client.get(f"{PREFIX}/apis/history")).json() == []


async def test_api_history_failure_delete_clear_and_prune(
    client, echo_server, monkeypatch
):
    monkeypatch.setattr(api_service, "MAX_HISTORY", 2)
    for _ in range(3):
        response = await client.post(
            f"{PREFIX}/apis/send",
            json={
                "method": "GET",
                "url": f"{echo_server}/echo",
                "params": [],
                "headers": [],
                "bodyType": "none",
                "body": "",
            },
        )
        assert response.status_code == 200

    history = (await client.get(f"{PREFIX}/apis/history")).json()
    assert len(history) == 2

    failed = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "GET",
            "url": "ftp://example.com/file",
            "params": [],
            "headers": [],
            "bodyType": "none",
            "body": "",
        },
    )
    assert failed.status_code == 400
    history = (await client.get(f"{PREFIX}/apis/history")).json()
    assert len(history) == 2
    errors = [item for item in history if item["error"]]
    assert len(errors) == 1
    assert errors[0]["statusCode"] is None

    bad_file = await client.post(
        f"{PREFIX}/apis/send",
        json={
            "method": "POST",
            "url": f"{echo_server}/upload",
            "params": [],
            "headers": [],
            "bodyType": "form-data",
            "body": "",
            "files": [
                {
                    "key": "file",
                    "filename": "bad.txt",
                    "contentType": "text/plain",
                    "dataBase64": "not base64!",
                }
            ],
        },
    )
    assert bad_file.status_code == 400
    history = (await client.get(f"{PREFIX}/apis/history")).json()
    assert any("base64" in (item["error"] or "") for item in history)
    error_name = next(
        item["name"] for item in history if "base64" in (item["error"] or "")
    )

    assert (
        await client.delete(f"{PREFIX}/apis/history/{error_name}")
    ).status_code == 400
    assert (
        await client.delete(
            f"{PREFIX}/apis/history/{error_name}", params={"confirm": "true"}
        )
    ).status_code == 204
    assert (
        await client.get(f"{PREFIX}/apis/history/{error_name}")
    ).status_code == 404
    assert (await client.delete(f"{PREFIX}/apis/history")).status_code == 400
    assert (
        await client.delete(f"{PREFIX}/apis/history", params={"confirm": "true"})
    ).status_code == 204
    assert (await client.get(f"{PREFIX}/apis/history")).json() == []


async def test_swagger_import_multipart_and_group(client):
    project = (
        await client.post(f"{PREFIX}/projects", json={"title": "上传项目"})
    ).json()
    doc = {
        "openapi": "3.0.0",
        "paths": {
            "/upload": {
                "post": {
                    "summary": "上传附件",
                    "tags": ["文件"],
                    "requestBody": {
                        "required": True,
                        "description": "上传内容",
                        "content": {
                            "multipart/form-data": {
                                "schema": {
                                    "type": "object",
                                    "required": ["title", "file"],
                                    "properties": {
                                        "title": {
                                            "type": "string",
                                            "example": "demo",
                                            "description": "附件标题",
                                        },
                                        "file": {
                                            "type": "string",
                                            "format": "binary",
                                            "description": "附件文件",
                                        },
                                        "note": {"type": "string"},
                                    },
                                }
                            }
                        },
                    },
                }
            }
        },
    }
    imported = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project["name"],
            "content": json.dumps(doc, ensure_ascii=False),
            "sync": True,
        },
    )
    assert imported.status_code == 200
    assert imported.json()["created"] == 1
    listed = (
        await client.get(f"{PREFIX}/apis", params={"project": project["name"]})
    ).json()
    assert len(listed) == 1
    assert listed[0]["groupName"] == "文件"
    detail = (await client.get(f"{PREFIX}/apis/{listed[0]['name']}")).json()
    assert detail["bodyType"] == "form-data"
    assert detail["body"] == ""
    assert detail["formFields"] == [
        {
            "key": "title",
            "value": "demo",
            "enabled": True,
            "kind": "text",
            "description": "附件标题",
        },
        {
            "key": "file",
            "value": "",
            "enabled": True,
            "kind": "file",
            "description": "附件文件",
        },
        {
            "key": "note",
            "value": "",
            "enabled": False,
            "kind": "text",
            "description": "",
        },
    ]
    assert detail["docs"]["body"]["contentType"] == "multipart/form-data"
    assert detail["docs"]["body"]["description"] == "上传内容"
    assert [field["description"] for field in detail["docs"]["body"]["fields"]] == [
        "附件标题",
        "附件文件",
        "",
    ]


async def test_swagger_docs_preserve_markdown_nested_fields_and_example(client):
    project = (
        await client.post(f"{PREFIX}/projects", json={"title": "详细文档项目"})
    ).json()
    long_note = "第一段说明，包含 `inline_code` 与 **加粗**。\n\n" + ("说明段落。" * 400) + "\n\n结尾标记"
    bulk_properties = {
        f"field_{index}": {"type": "string", "description": f"字段 {index}"}
        for index in range(95)
    }
    doc = {
        "openapi": "3.0.0",
        "paths": {
            "/questions": {
                "post": {
                    "summary": "创建题目",
                    "description": "接口说明\n\n```json\n{\"ok\": true}\n```",
                    "requestBody": {
                        "description": "请求体说明",
                        "content": {
                            "application/json": {
                                "example": {"data": {"type": "single", "stem": "题干"}},
                                "schema": {
                                    "type": "object",
                                    "required": ["data"],
                                    "properties": {
                                        "data": {
                                            "type": "object",
                                            "description": long_note,
                                            "properties": {
                                                "bank_id": {
                                                    "type": "integer",
                                                    "description": "归属题库",
                                                },
                                                "type": {
                                                    "type": "string",
                                                    "description": "题型",
                                                    "enum": ["single", "multiple"],
                                                },
                                                "options": {
                                                    "type": "object",
                                                    "description": "选项对象",
                                                    "properties": {
                                                        "rows": {
                                                            "type": "array",
                                                            "items": {
                                                                "type": "object",
                                                                "properties": {
                                                                    "cells": {
                                                                        "type": "array",
                                                                        "items": {
                                                                            "type": "object",
                                                                            "properties": {
                                                                                "value": {
                                                                                    "type": "string",
                                                                                    "description": "最深层字段",
                                                                                }
                                                                            },
                                                                        },
                                                                    }
                                                                },
                                                            },
                                                        }
                                                    },
                                                },
                                                "tags": {
                                                    "type": "array",
                                                    "items": {
                                                        "type": "string",
                                                        "enum": ["a", "b"],
                                                    },
                                                    "description": "标签",
                                                },
                                            },
                                        }
                                    },
                                },
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "成功",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "id": {"type": "string", "description": "题目 ID"}
                                        },
                                    },
                                    "example": {"id": "q-1"},
                                }
                            },
                        }
                    },
                }
            },
            "/bulk": {
                "post": {
                    "summary": "批量创建",
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": bulk_properties,
                                }
                            }
                        }
                    },
                }
            },
        },
    }
    imported = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project["name"],
            "content": json.dumps(doc, ensure_ascii=False),
            "sync": True,
        },
    )
    assert imported.status_code == 200
    assert imported.json()["created"] == 2
    listed = (
        await client.get(f"{PREFIX}/apis", params={"project": project["name"]})
    ).json()
    assert set(imported.json()["createdNames"]) == {item["name"] for item in listed}
    question = next(item for item in listed if item["title"] == "创建题目")
    detail = (await client.get(f"{PREFIX}/apis/{question['name']}")).json()
    docs = detail["docs"]
    assert "```json" in docs["description"]
    body = docs["body"]
    assert body["description"] == "请求体说明"
    assert json.loads(body["example"]) == {"data": {"type": "single", "stem": "题干"}}
    fields = {item["name"]: item for item in body["fields"]}
    assert fields["data"]["required"] is True
    assert fields["data"]["type"] == "object"
    assert fields["data"]["description"] == long_note
    assert fields["data.options.rows[].cells[].value"]["description"] == "最深层字段"
    assert fields["data.type"]["enum"] == ["single", "multiple"]
    assert fields["data.tags"]["enum"] == ["a", "b"]
    assert json.loads(docs["responses"][0]["example"]) == {"id": "q-1"}
    assert docs["responses"][0]["fields"][0]["description"] == "题目 ID"

    bulk = next(item for item in listed if item["title"] == "批量创建")
    bulk_detail = (await client.get(f"{PREFIX}/apis/{bulk['name']}")).json()
    bulk_fields = bulk_detail["docs"]["body"]["fields"]
    assert len(bulk_fields) == 95
    assert bulk_fields[-1]["name"] == "field_94"
    # 未提供显式示例时按 Schema 生成请求体示例
    assert json.loads(bulk_detail["docs"]["body"]["example"])["field_94"] == ""


class _AuthSwaggerHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self, body: str = "") -> None:
        records = getattr(self.server, "records", None)
        if records is not None:
            records.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "headers": {key.lower(): value for key, value in self.headers.items()},
                    "body": body,
                }
            )

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length else b""
        body = raw.decode("utf-8", errors="replace")
        self._record(body)
        if urlsplit(self.path).path == "/api/users/login/":
            try:
                payload = json.loads(body or "{}")
            except ValueError:
                payload = {}
            if payload.get("username") == "admin" and payload.get("password") == "secret":
                self._send_json(200, {"access": "token-123", "refresh": "refresh-123"})
            else:
                self._send_json(401, {"detail": "用户名或密码错误"})
            return
        self._send_json(404, {"detail": "not found"})

    def do_GET(self) -> None:
        self._record()
        parts = urlsplit(self.path)
        path = parts.path
        query = parse_qs(parts.query)
        auth = self.headers.get("Authorization", "")
        if path == "/swagger/":
            if auth != "Bearer token-123":
                self._send_json(
                    401, {"detail": "Authentication credentials were not provided."}
                )
                return
            self._send_json(
                200,
                {
                    "openapi": "3.0.0",
                    "paths": {"/ping": {"get": {"summary": "授权 Ping"}}},
                },
            )
            return
        if path == "/static-swagger.json":
            if auth != "Bearer static-token":
                self._send_json(401, {"detail": "bad token"})
                return
            self._send_json(
                200,
                {
                    "openapi": "3.0.0",
                    "paths": {"/static": {"get": {"summary": "静态 Token"}}},
                },
            )
            return
        if path == "/basic-swagger.json":
            expected = "Basic " + base64.b64encode(b"admin:pass").decode("ascii")
            if auth != expected:
                self._send_json(401, {"detail": "bad basic"})
                return
            self._send_json(
                200,
                {
                    "openapi": "3.0.0",
                    "paths": {"/basic": {"get": {"summary": "Basic 接口"}}},
                },
            )
            return
        if path == "/apikey-swagger.json":
            header_key = self.headers.get("X-API-Key")
            query_key = (query.get("api_key") or [""])[0]
            if header_key != "key-123" and query_key != "key-123":
                self._send_json(401, {"detail": "bad api key"})
                return
            self._send_json(
                200,
                {
                    "openapi": "3.0.0",
                    "paths": {"/apikey": {"get": {"summary": "API Key 接口"}}},
                },
            )
            return
        self._send_json(404, {"detail": "not found"})


@pytest.fixture
def auth_swagger_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AuthSwaggerHandler)
    server.records = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", server.records
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


async def test_swagger_import_fetches_with_environment_auth(client, auth_swagger_server):
    base, records = auth_swagger_server
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json={
                "title": "授权 Swagger 项目",
                "environments": [
                    {
                        "name": "开发环境",
                        "url": base,
                        "variables": [
                            {"key": "username", "value": "admin"},
                            {"key": "password", "value": "secret"},
                        ],
                        "auth": {
                            "type": "bearer",
                            "autoLogin": {
                                "enabled": True,
                                "loginUrl": "/api/users/login/",
                                "loginBody": '{"username":"{{username}}","password":"{{password}}"}',
                                "tokenPath": "access",
                            },
                        },
                    },
                    {
                        "name": "测试环境",
                        "url": base,
                        "auth": {"type": "bearer", "token": "static-token"},
                    },
                    {
                        "name": "生产环境",
                        "url": base,
                        "auth": {"type": "basic", "username": "admin", "password": "pass"},
                    },
                    {
                        "name": "预发环境",
                        "url": base,
                        "auth": {
                            "type": "apiKey",
                            "key": "X-API-Key",
                            "value": "key-123",
                            "location": "header",
                        },
                    },
                    {
                        "name": "本地环境",
                        "url": base,
                        "auth": {
                            "type": "apiKey",
                            "key": "api_key",
                            "value": "key-123",
                            "location": "query",
                        },
                    },
                ],
            },
        )
    ).json()
    project_name = project["name"]

    imported = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/swagger/?format=openapi",
            "environment": "开发环境",
            "sync": True,
        },
    )
    assert imported.status_code == 200
    assert imported.json()["created"] == 1
    login_record = next(
        record
        for record in records
        if record["method"] == "POST" and record["path"] == "/api/users/login/"
    )
    assert json.loads(login_record["body"]) == {"username": "admin", "password": "secret"}
    swagger_record = next(
        record
        for record in records
        if record["method"] == "GET" and record["path"].startswith("/swagger/")
    )
    assert swagger_record["headers"]["authorization"] == "Bearer token-123"
    listed = (
        await client.get(f"{PREFIX}/apis", params={"project": project_name})
    ).json()
    detail = (await client.get(f"{PREFIX}/apis/{listed[0]['name']}")).json()
    assert detail["title"] == "授权 Ping"
    assert detail["environment"] == "开发环境"

    # 不传 environment 时按地址前缀命中项目环境并沿用其自动登录
    matched = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/swagger/?format=openapi",
            "sync": False,
        },
    )
    assert matched.status_code == 200
    assert matched.json()["skipped"] == 1

    static_bearer = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/static-swagger.json",
            "environment": "测试环境",
            "sync": True,
        },
    )
    assert static_bearer.status_code == 200
    assert static_bearer.json()["created"] == 1
    static_record = next(
        record
        for record in records
        if record["method"] == "GET" and record["path"] == "/static-swagger.json"
    )
    assert static_record["headers"]["authorization"] == "Bearer static-token"

    basic = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/basic-swagger.json",
            "environment": "生产环境",
            "sync": True,
        },
    )
    assert basic.status_code == 200
    basic_record = next(
        record
        for record in records
        if record["method"] == "GET" and record["path"] == "/basic-swagger.json"
    )
    assert basic_record["headers"]["authorization"] == (
        "Basic " + base64.b64encode(b"admin:pass").decode("ascii")
    )

    api_key_header = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/apikey-swagger.json",
            "environment": "预发环境",
            "sync": True,
        },
    )
    assert api_key_header.status_code == 200
    header_record = next(
        record
        for record in records
        if record["method"] == "GET"
        and record["path"] == "/apikey-swagger.json"
        and record["headers"].get("x-api-key") == "key-123"
    )
    assert header_record["headers"]["x-api-key"] == "key-123"

    api_key_query = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project_name,
            "sourceUrl": f"{base}/apikey-swagger.json",
            "environment": "本地环境",
            "sync": True,
        },
    )
    assert api_key_query.status_code == 200
    query_record = next(
        record
        for record in records
        if record["method"] == "GET" and "api_key=key-123" in record["path"]
    )
    assert query_record["path"].startswith("/apikey-swagger.json?")


async def test_swagger_import_auth_errors(client, auth_swagger_server):
    base, _records = auth_swagger_server
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json={
                "title": "授权失败项目",
                "environments": [
                    {
                        "name": "开发环境",
                        "url": base,
                        "variables": [
                            {"key": "username", "value": "admin"},
                            {"key": "password", "value": "wrong"},
                        ],
                        "auth": {
                            "type": "bearer",
                            "autoLogin": {
                                "enabled": True,
                                "loginUrl": "/api/users/login/",
                                "loginBody": '{"username":"{{username}}","password":"{{password}}"}',
                                "tokenPath": "access",
                            },
                        },
                    }
                ],
            },
        )
    ).json()
    failed = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project["name"],
            "sourceUrl": f"{base}/swagger/",
            "environment": "开发环境",
            "sync": True,
        },
    )
    assert failed.status_code == 502
    message = failed.json()["error"]["message"]
    assert "自动获取 Swagger 访问 Token 失败（HTTP 401）" in message
    assert "用户名或密码错误" in message

    missing_env = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": project["name"],
            "sourceUrl": f"{base}/swagger/",
            "environment": "不存在",
            "sync": True,
        },
    )
    assert missing_env.status_code == 400
    assert "所选环境不存在" in missing_env.json()["error"]["message"]

    public = (
        await client.post(f"{PREFIX}/projects", json={"title": "无鉴权项目"})
    ).json()
    unauthorized = await client.post(
        f"{PREFIX}/apis/swagger/import",
        json={
            "project": public["name"],
            "sourceUrl": f"{base}/swagger/",
            "sync": True,
        },
    )
    assert unauthorized.status_code == 502
    unauthorized_message = unauthorized.json()["error"]["message"]
    assert "拉取 Swagger 失败：HTTP 401" in unauthorized_message
    assert "默认鉴权" in unauthorized_message
