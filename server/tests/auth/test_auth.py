from httpx import ASGITransport, AsyncClient

from tests.helpers import PREFIX


def new_client(app, **kwargs) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", **kwargs
    )


async def test_register_login_me_logout(app):
    async with new_client(app) as client:
        registered = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "alice", "password": "secret12345", "displayName": "Alice"},
        )
        assert registered.status_code == 200
        assert registered.json()["username"] == "alice"
        # 第一个注册的用户是管理员
        assert registered.json()["role"] == "admin"

        me = await client.get(f"{PREFIX}/auth/me")
        assert me.status_code == 200
        assert me.json()["displayName"] == "Alice"
        assert me.json()["legacy"] is False

        assert (await client.post(f"{PREFIX}/auth/logout")).status_code == 204
        assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401

        logged_in = await client.post(
            f"{PREFIX}/auth/login",
            json={"username": "alice", "password": "secret12345"},
        )
        assert logged_in.status_code == 200
        assert (await client.get(f"{PREFIX}/auth/me")).status_code == 200


async def test_register_validation(app):
    async with new_client(app) as client:
        weak = await client.post(
            f"{PREFIX}/auth/register", json={"username": "bob", "password": "short"}
        )
        assert weak.status_code == 400
        assert "10 位" in weak.json()["error"]["message"]

        invalid_name = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "Bad Name", "password": "secret12345"},
        )
        assert invalid_name.status_code == 400

        ok = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "bob", "password": "secret12345"},
        )
        assert ok.status_code == 200
        # 每个用例是独立内存库，bob 在这个库里也是第一个用户
        assert ok.json()["role"] == "admin"

        duplicate = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "bob", "password": "secret12345"},
        )
        assert duplicate.status_code == 409


async def test_wrong_password_and_rate_limit(app):
    async with new_client(app) as client:
        await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "ratelimit", "password": "secret12345"},
        )
        for _ in range(5):
            response = await client.post(
                f"{PREFIX}/auth/login",
                json={"username": "ratelimit", "password": "wrong123456"},
            )
            assert response.status_code == 401

        blocked = await client.post(
            f"{PREFIX}/auth/login",
            json={"username": "ratelimit", "password": "secret12345"},
        )
        assert blocked.status_code == 429
        assert "尝试次数过多" in blocked.json()["error"]["message"]


async def test_two_users_do_not_share_data(app):
    async with new_client(app) as alice:
        await alice.post(
            f"{PREFIX}/auth/register",
            json={"username": "alice2", "password": "secret12345"},
        )
        project = (
            await alice.post(f"{PREFIX}/projects", json={"title": "Alice 的项目"})
        ).json()
        await alice.post(
            f"{PREFIX}/todos",
            json={"title": "Alice 的待办", "priority": "LOW", "project": project["name"]},
        )

        async with new_client(app) as bob:
            await bob.post(
                f"{PREFIX}/auth/register",
                json={"username": "bob2", "password": "secret12345"},
            )
            assert (await bob.get(f"{PREFIX}/projects")).json() == []
            assert (await bob.get(f"{PREFIX}/todos")).json()["items"] == []
            assert (
                await bob.get(f"{PREFIX}/search", params={"q": "Alice"})
            ).json()["hits"] == []

            # 拿别人项目/待办的 name 也读不到、删不掉
            todos = (await alice.get(f"{PREFIX}/todos")).json()["items"]
            assert todos
            assert (
                await bob.delete(
                    f"{PREFIX}/todos/{todos[0]['name']}", params={"confirm": "true"}
                )
            ).status_code == 404
            assert (
                await bob.delete(
                    f"{PREFIX}/projects/{project['name']}", params={"confirm": "true"}
                )
            ).status_code == 404


async def test_api_token_belongs_to_user(app):
    async with new_client(app) as alice:
        await alice.post(
            f"{PREFIX}/auth/register",
            json={"username": "tokenuser", "password": "secret12345"},
        )
        await alice.post(f"{PREFIX}/projects", json={"title": "令牌项目"})

        created = await alice.post(
            f"{PREFIX}/auth/tokens", json={"name": "mcp"}
        )
        assert created.status_code == 200
        token = created.json()["token"]
        assert token.startswith("pat_")
        token_id = created.json()["id"]

        async with new_client(
            app, headers={"Authorization": f"Bearer {token}"}
        ) as via_token:
            me = await via_token.get(f"{PREFIX}/auth/me")
            assert me.json()["username"] == "tokenuser"
            assert len((await via_token.get(f"{PREFIX}/projects")).json()) == 1

        assert (
            await alice.delete(f"{PREFIX}/auth/tokens/{token_id}")
        ).status_code == 204
        async with new_client(
            app, headers={"Authorization": f"Bearer {token}"}
        ) as revoked:
            assert (await revoked.get(f"{PREFIX}/projects")).status_code == 401


async def test_legacy_token_still_works(client):
    me = await client.get(f"{PREFIX}/auth/me")
    assert me.status_code == 200
    assert me.json()["legacy"] is True
    assert me.json()["username"] == "tester"
    # 兼容令牌不能创建个人令牌
    assert (
        await client.post(f"{PREFIX}/auth/tokens", json={"name": "x"})
    ).status_code == 400


async def test_legacy_token_cookie_opens_pages(app):
    # 本地预览按文档直接用 dev-token 打开页面，不要求先注册账号
    async with new_client(app, cookies={"workspace_token": "test-token"}) as client:
        workspace = await client.get("/workspace")
        assert workspace.status_code == 200
        assert 'data-username="tester"' in workspace.text
        assert (await client.get("/admin")).status_code == 200


async def test_register_duplicate_race_returns_conflict(app, monkeypatch):
    from app.modules.auth import service as auth_service

    async with new_client(app) as client:
        first = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "raceuser", "password": "secret12345"},
        )
        assert first.status_code == 200

        async def always_missing(_session, _username):
            return None

        monkeypatch.setattr(auth_service, "get_user_by_username", always_missing)
        second = await client.post(
            f"{PREFIX}/auth/register",
            json={"username": "raceuser", "password": "secret12345"},
        )
        assert second.status_code == 409


async def test_change_password_keeps_current_session_and_revokes_others(app):
    async with new_client(app) as current, new_client(app) as other:
        registered = await current.post(
            f"{PREFIX}/auth/register",
            json={"username": "passuser", "password": "secret12345"},
        )
        assert registered.status_code == 200
        assert (
            await other.post(
                f"{PREFIX}/auth/login",
                json={"username": "passuser", "password": "secret12345"},
            )
        ).status_code == 200
        assert (await other.get(f"{PREFIX}/auth/me")).status_code == 200

        changed = await current.post(
            f"{PREFIX}/auth/password",
            json={"old_password": "secret12345", "new_password": "newsecret12345"},
        )
        assert changed.status_code == 204
        assert (await current.get(f"{PREFIX}/auth/me")).status_code == 200
        assert (await other.get(f"{PREFIX}/auth/me")).status_code == 401
        assert (
            await other.post(
                f"{PREFIX}/auth/login",
                json={"username": "passuser", "password": "newsecret12345"},
            )
        ).status_code == 200


async def test_pages_escape_user_input_and_block_open_redirect(app):
    async with new_client(app) as client:
        page = await client.get(
            "/login", params={"next": '/workspace"><script>alert(1)</script>'}
        )
        assert page.status_code == 200
        assert "<script>alert(1)</script>" not in page.text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text

        failed = await client.post(
            "/login",
            data={
                "username": '"><script>alert(1)</script>',
                "password": "wrong-password-1",
                "next": "/\\evil.example",
            },
        )
        assert failed.status_code == 401
        assert "<script>alert(1)</script>" not in failed.text

        display = '\"><img src=x onerror=alert(1)>'
        registered = await client.post(
            f"{PREFIX}/auth/register",
            json={
                "username": "escaper",
                "password": "secret12345",
                "displayName": display,
            },
        )
        assert registered.status_code == 200
        workspace = await client.get("/workspace")
        assert "<img src=x onerror=alert(1)>" not in workspace.text
        assert "&lt;img" in workspace.text
        admin_page = await client.get("/admin")
        assert admin_page.status_code == 200
        assert "<img src=x onerror=alert(1)>" not in admin_page.text

        login = await client.post(
            "/login",
            data={
                "username": "escaper",
                "password": "secret12345",
                "next": "//evil.example",
            },
            follow_redirects=False,
        )
        assert login.status_code == 303
        assert login.headers["location"] == "/workspace"
