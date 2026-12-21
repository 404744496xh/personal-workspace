"""账号头像：预设 SVG、上传图片附件、权限与默认回退。"""

import base64

from httpx import ASGITransport, AsyncClient

from tests.helpers import PREFIX


def cookie_client(app) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def svg_data_url(svg: str) -> str:
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


PRESET = svg_data_url(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<circle cx="32" cy="32" r="32" fill="#3b82f6"/></svg>'
)


async def register(client: AsyncClient, username: str) -> None:
    response = await client.post(
        f"{PREFIX}/auth/register",
        json={"username": username, "password": "secret12345", "displayName": username},
    )
    assert response.status_code == 200


async def test_avatar_preset_patch_me_and_page(app):
    async with cookie_client(app) as alice:
        await register(alice, "alice")

        patched = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": PRESET}
        )
        assert patched.status_code == 200
        assert patched.json()["avatar"] == PRESET
        assert patched.json()["displayName"] == "alice"

        me = (await alice.get(f"{PREFIX}/auth/me")).json()
        assert me["avatar"] == PRESET

        page = await alice.get("/workspace")
        assert page.status_code == 200
        assert f'data-avatar="{PRESET}"' in page.text

        # 只改昵称不会清掉头像
        renamed = await alice.patch(
            f"{PREFIX}/auth/profile", json={"displayName": "Alice"}
        )
        assert renamed.status_code == 200
        assert renamed.json()["displayName"] == "Alice"
        assert renamed.json()["avatar"] == PRESET

        # 空串恢复首字母默认头像
        cleared = await alice.patch(f"{PREFIX}/auth/profile", json={"avatar": ""})
        assert cleared.status_code == 200
        assert cleared.json()["avatar"] == ""
        assert (await alice.get(f"{PREFIX}/auth/me")).json()["avatar"] == ""
        page = await alice.get("/workspace")
        assert 'data-avatar=""' in page.text


async def test_avatar_attachment_upload_and_validation(app):
    async with cookie_client(app) as alice:
        await register(alice, "alice")
        image = await alice.post(
            f"{PREFIX}/attachments",
            files={"file": ("avatar.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")},
        )
        assert image.status_code == 200
        image_url = image.json()["url"]
        patched = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": image_url}
        )
        assert patched.status_code == 200
        assert patched.json()["avatar"] == image_url

        text = await alice.post(
            f"{PREFIX}/attachments",
            files={"file": ("note.txt", b"not an image", "text/plain")},
        )
        assert text.status_code == 200
        not_image = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": text.json()["url"]}
        )
        assert not_image.status_code == 400

        external = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": "https://example.com/a.png"}
        )
        assert external.status_code == 400

        unsafe_svg = svg_data_url("<svg><script>alert(1)</script></svg>")
        unsafe = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": unsafe_svg}
        )
        assert unsafe.status_code == 400

        bob_attachment = None
        async with cookie_client(app) as bob:
            await register(bob, "bob")
            uploaded = await bob.post(
                f"{PREFIX}/attachments",
                files={"file": ("bob.png", b"\x89PNG\r\n\x1a\n" + b"1" * 32, "image/png")},
            )
            assert uploaded.status_code == 200
            bob_attachment = uploaded.json()["url"]
        stolen = await alice.patch(
            f"{PREFIX}/auth/profile", json={"avatar": bob_attachment}
        )
        assert stolen.status_code == 400


async def test_legacy_token_has_empty_avatar(client):
    me = await client.get(f"{PREFIX}/auth/me")
    assert me.status_code == 200
    assert me.json()["avatar"] == ""
