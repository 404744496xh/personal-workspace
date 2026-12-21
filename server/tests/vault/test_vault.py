import base64
import io
import zipfile
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

PREFIX = "/api/v1"

SALT = base64.b64encode(b"0123456789abcdef").decode()
WRAPPED_KEY = base64.b64encode(b"w" * 64).decode()
CIPHERTEXT = base64.b64encode(b"c" * 64).decode()
UPDATED_CIPHERTEXT = base64.b64encode(b"d" * 80).decode()


def key_payload(**overrides):
    payload = {
        "kdf": "PBKDF2-SHA256",
        "iterations": 600_000,
        "salt": SALT,
        "wrappedKey": WRAPPED_KEY,
        "keyVersion": 1,
    }
    payload.update(overrides)
    return payload


def item_payload(item_id: str = "item-0001-aaaa", ciphertext: str = CIPHERTEXT, **extra):
    payload = {"id": item_id, "ciphertext": ciphertext}
    payload.update(extra)
    return payload


def new_client(app, **kwargs) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", **kwargs)


async def setup_vault(client) -> None:
    response = await client.post(f"{PREFIX}/vault/setup", json=key_payload())
    assert response.status_code == 200, response.text


async def test_vault_requires_auth(anon_client):
    response = await anon_client.get(f"{PREFIX}/vault")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_setup_and_get_state_only_returns_ciphertext_fields(client):
    before = await client.get(f"{PREFIX}/vault")
    assert before.status_code == 200
    assert before.json() == {"initialized": False, "vault": None, "items": []}

    created = await client.post(f"{PREFIX}/vault/setup", json=key_payload())
    assert created.status_code == 200
    body = created.json()
    assert body["initialized"] is True
    assert body["items"] == []
    assert set(body) == {"initialized", "vault", "items"}
    assert set(body["vault"]) == {
        "kdf",
        "iterations",
        "salt",
        "wrappedKey",
        "keyVersion",
        "updatedAt",
    }
    assert body["vault"]["wrappedKey"] == WRAPPED_KEY

    again = await client.post(f"{PREFIX}/vault/setup", json=key_payload())
    assert again.status_code == 409

    state = await client.get(f"{PREFIX}/vault")
    assert state.status_code == 200
    assert state.json()["initialized"] is True
    assert state.json()["vault"]["iterations"] == 600_000


async def test_setup_and_item_reject_plaintext_extra_fields(client):
    plaintext_setup = await client.post(
        f"{PREFIX}/vault/setup", json=key_payload(title="明文标题")
    )
    assert plaintext_setup.status_code == 400

    bad_kdf = await client.post(f"{PREFIX}/vault/setup", json=key_payload(kdf="MD5"))
    assert bad_kdf.status_code == 400
    bad_salt = await client.post(
        f"{PREFIX}/vault/setup", json=key_payload(salt="not-base64!!")
    )
    assert bad_salt.status_code == 400
    weak = await client.post(f"{PREFIX}/vault/setup", json=key_payload(iterations=1000))
    assert weak.status_code == 400

    await setup_vault(client)
    plaintext_item = await client.post(
        f"{PREFIX}/vault/items", json=item_payload(title="明文标题")
    )
    assert plaintext_item.status_code == 400


async def test_item_crud_and_revision_conflict(client):
    never_setup = await client.post(f"{PREFIX}/vault/items", json=item_payload())
    assert never_setup.status_code == 400

    await setup_vault(client)
    created = await client.post(f"{PREFIX}/vault/items", json=item_payload())
    assert created.status_code == 200
    first = created.json()
    assert set(first) == {"id", "ciphertext", "revision", "createdAt", "updatedAt"}
    assert first["id"] == "item-0001-aaaa"
    assert first["ciphertext"] == CIPHERTEXT
    assert first["revision"] == 1

    duplicate = await client.post(f"{PREFIX}/vault/items", json=item_payload())
    assert duplicate.status_code == 409

    updated = await client.put(
        f"{PREFIX}/vault/items/item-0001-aaaa",
        json={"ciphertext": UPDATED_CIPHERTEXT, "expectedRevision": 1},
    )
    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert updated.json()["ciphertext"] == UPDATED_CIPHERTEXT

    stale = await client.put(
        f"{PREFIX}/vault/items/item-0001-aaaa",
        json={"ciphertext": CIPHERTEXT, "expectedRevision": 1},
    )
    assert stale.status_code == 409

    state = await client.get(f"{PREFIX}/vault")
    assert len(state.json()["items"]) == 1
    assert state.json()["items"][0]["ciphertext"] == UPDATED_CIPHERTEXT

    without_confirm = await client.delete(f"{PREFIX}/vault/items/item-0001-aaaa")
    assert without_confirm.status_code == 400
    deleted = await client.delete(
        f"{PREFIX}/vault/items/item-0001-aaaa", params={"confirm": "true"}
    )
    assert deleted.status_code == 204
    assert (await client.get(f"{PREFIX}/vault")).json()["items"] == []


async def test_invalid_item_payloads_rejected(client):
    await setup_vault(client)
    bad_id = await client.post(
        f"{PREFIX}/vault/items", json=item_payload(item_id="a")
    )
    assert bad_id.status_code == 400
    bad_base64 = await client.post(
        f"{PREFIX}/vault/items", json=item_payload(ciphertext="not-base64!!")
    )
    assert bad_base64.status_code == 400
    too_large = await client.post(
        f"{PREFIX}/vault/items",
        json=item_payload(ciphertext=base64.b64encode(b"x" * 60_000).decode()),
    )
    assert too_large.status_code == 400


async def test_restore_replaces_vault_atomically(client):
    await setup_vault(client)
    await client.post(f"{PREFIX}/vault/items", json=item_payload())

    new_salt = base64.b64encode(b"fedcba9876543210").decode()
    new_wrapped = base64.b64encode(b"n" * 72).decode()
    backup_item = "backup-0001-aaaa"
    backup_ciphertext = base64.b64encode(b"b" * 64).decode()
    restored = await client.put(
        f"{PREFIX}/vault/restore",
        json={
            "vault": key_payload(
                salt=new_salt, wrappedKey=new_wrapped, keyVersion=2
            ),
            "items": [{"id": backup_item, "ciphertext": backup_ciphertext}],
        },
    )
    assert restored.status_code == 200
    body = restored.json()
    assert body["vault"]["salt"] == new_salt
    assert [item["id"] for item in body["items"]] == [backup_item]
    assert body["items"][0]["ciphertext"] == backup_ciphertext

    state = await client.get(f"{PREFIX}/vault")
    assert [item["id"] for item in state.json()["items"]] == [backup_item]

    duplicate = await client.put(
        f"{PREFIX}/vault/restore",
        json={
            "vault": key_payload(),
            "items": [
                {"id": backup_item, "ciphertext": backup_ciphertext},
                {"id": backup_item, "ciphertext": backup_ciphertext},
            ],
        },
    )
    assert duplicate.status_code == 400
    # 失败的恢复不能改动现有数据
    still = await client.get(f"{PREFIX}/vault")
    assert [item["id"] for item in still.json()["items"]] == [backup_item]


async def test_restore_can_initialize_empty_vault(client):
    response = await client.put(
        f"{PREFIX}/vault/restore",
        json={
            "vault": key_payload(),
            "items": [{"id": "backup-0002-bbbb", "ciphertext": CIPHERTEXT}],
        },
    )
    assert response.status_code == 200
    assert response.json()["initialized"] is True
    assert len(response.json()["items"]) == 1


async def test_update_key_rewraps_without_touching_items(client):
    await setup_vault(client)
    await client.post(f"{PREFIX}/vault/items", json=item_payload())

    new_salt = base64.b64encode(b"fedcba9876543210").decode()
    new_wrapped = base64.b64encode(b"n" * 72).decode()
    updated = await client.put(
        f"{PREFIX}/vault/key",
        json=key_payload(salt=new_salt, wrappedKey=new_wrapped, keyVersion=2),
    )
    assert updated.status_code == 200
    assert updated.json()["vault"]["salt"] == new_salt
    assert updated.json()["vault"]["wrappedKey"] == new_wrapped
    assert updated.json()["vault"]["keyVersion"] == 2
    assert len(updated.json()["items"]) == 1


async def test_vault_is_scoped_to_owner(app):
    async with new_client(app) as alice:
        await alice.post(
            f"{PREFIX}/auth/register",
            json={"username": "vault_alice", "password": "secret12345"},
        )
        await setup_vault(alice)
        await alice.post(f"{PREFIX}/vault/items", json=item_payload())

        async with new_client(app) as bob:
            await bob.post(
                f"{PREFIX}/auth/register",
                json={"username": "vault_bob", "password": "secret12345"},
            )
            state = await bob.get(f"{PREFIX}/vault")
            assert state.status_code == 200
            assert state.json() == {"initialized": False, "vault": None, "items": []}

            # 拿不到、改不了、删不掉别人的条目和密钥头
            assert (
                await bob.put(
                    f"{PREFIX}/vault/items/item-0001-aaaa",
                    json={"ciphertext": UPDATED_CIPHERTEXT, "expectedRevision": 1},
                )
            ).status_code == 404
            assert (
                await bob.delete(
                    f"{PREFIX}/vault/items/item-0001-aaaa", params={"confirm": "true"}
                )
            ).status_code == 404
            assert (await bob.put(f"{PREFIX}/vault/key", json=key_payload())).status_code == 404

            # 每个用户可以各自初始化自己的保险箱
            await setup_vault(bob)
            assert (await bob.get(f"{PREFIX}/vault")).json()["items"] == []


async def test_vault_stays_out_of_search_and_backup(client):
    await setup_vault(client)
    await client.post(f"{PREFIX}/vault/items", json=item_payload())

    search = await client.get(f"{PREFIX}/search", params={"q": "item-0001-aaaa"})
    assert search.status_code == 200
    assert search.json()["hits"] == []

    exported = await client.get(f"{PREFIX}/backup")
    assert exported.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        for name in archive.namelist():
            assert "vault" not in name.lower()
            if name.endswith(".ndjson"):
                assert "item-0001-aaaa" not in archive.read(name).decode("utf-8")


@pytest.mark.parametrize(
    "forbidden",
    ["app.core.ai", "modules.rag", "modules.search", "modules.reports", "modules.backup", "httpx"],
)
def test_vault_module_has_no_ai_or_search_dependencies(forbidden):
    root = Path(__file__).resolve().parents[2] / "app" / "modules" / "vault"
    for path in root.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert forbidden not in source, f"{path.name} 不应依赖 {forbidden}"


def test_search_and_reports_do_not_touch_vault():
    app_root = Path(__file__).resolve().parents[2] / "app" / "modules"
    for module in ("search", "reports", "rag"):
        for path in (app_root / module).glob("*.py"):
            source = path.read_text(encoding="utf-8").lower()
            assert "vaultitem" not in source
            assert "workspace_vault" not in source
