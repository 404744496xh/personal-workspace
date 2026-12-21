import re

from httpx import ASGITransport, AsyncClient

from tests.helpers import PREFIX


def _cookie_client(app) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_request_id_is_echoed_or_generated(client):
    echoed = await client.get("/healthz", headers={"X-Request-ID": "req-123"})
    assert echoed.headers["X-Request-ID"] == "req-123"

    generated = await client.get("/healthz")
    assert re.fullmatch(r"[0-9a-f]{16}", generated.headers["X-Request-ID"])


async def test_metrics_requires_admin(client, anon_client):
    assert (await anon_client.get("/metrics")).status_code == 401

    await client.get("/healthz")
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "workspace_requests_total" in response.text
    assert 'route="/healthz"' in response.text


async def test_metrics_forbidden_for_member(app):
    async with _cookie_client(app) as member:
        await member.post(
            f"{PREFIX}/auth/register",
            json={"username": "metricuser", "password": "secret12345"},
        )
        await member.post(
            f"{PREFIX}/auth/logout",
        )
        # 第一个注册用户是管理员，再建一个成员验证 403
        async with _cookie_client(app) as other:
            await other.post(
                f"{PREFIX}/auth/register",
                json={"username": "metricmember", "password": "secret12345"},
            )
            assert (await other.get("/metrics")).status_code == 403
