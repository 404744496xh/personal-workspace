"""保险箱接口：只收发密文，没有任何面向搜索/AI 的读取入口。"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, require_confirm
from app.modules.vault import service
from app.modules.vault.schemas import (
    VaultItemCreateRequest,
    VaultItemUpdateRequest,
    VaultItemView,
    VaultKeyRequest,
    VaultRestoreRequest,
    VaultView,
)
from app.modules.vault.views import item_view, vault_view

router = APIRouter(prefix="/vault", tags=["vault"])


@router.get("", response_model=VaultView, summary="读取保险箱密文数据")
async def get_vault(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultView:
    """返回 `{initialized, vault, items}`；`vault` 为密钥包裹头（kdf / iterations / salt / wrappedKey / keyVersion / updatedAt），`items` 为条目密文与 revision。服务端不接触主密码与明文。"""
    header = await service.get_vault(session, owner)
    items = await service.list_items(session, owner) if header is not None else []
    return vault_view(header, items)


@router.post("/setup", response_model=VaultView, summary="初始化保险箱")
async def setup_vault(
    payload: VaultKeyRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultView:
    """提交主密码派生的密钥包裹头 `{kdf, iterations, salt, wrappedKey, keyVersion?}`；`kdf` 仅支持 `PBKDF2-SHA256`，迭代次数 100000–5000000。"""
    header = await service.setup(session, owner, payload)
    return vault_view(header, [])


@router.put("/key", response_model=VaultView, summary="更换主密码")
async def update_vault_key(
    payload: VaultKeyRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultView:
    """用新主密码重新包裹数据密钥，提交新的密钥包裹头；返回更新后的保险箱密文数据。"""
    header = await service.update_key(session, owner, payload)
    items = await service.list_items(session, owner)
    return vault_view(header, items)


@router.put("/restore", response_model=VaultView, summary="从加密备份恢复保险箱")
async def restore_vault(
    payload: VaultRestoreRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultView:
    """提交 `{vault, items}`，整体覆盖当前保险箱密钥包裹头与全部条目，返回恢复后的密文数据。"""
    header, items = await service.restore(session, owner, payload)
    return vault_view(header, items)


@router.post("/items", response_model=VaultItemView, summary="新建保险箱条目")
async def create_vault_item(
    payload: VaultItemCreateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultItemView:
    """提交 `{id, ciphertext}`（客户端加密结果，`ciphertext` 为 base64 密文），返回条目元数据与 revision。"""
    return item_view(await service.create_item(session, owner, payload))


@router.put("/items/{item_id}", response_model=VaultItemView, summary="更新保险箱条目")
async def update_vault_item(
    item_id: str,
    payload: VaultItemUpdateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> VaultItemView:
    """提交 `{ciphertext, expectedRevision}` 以乐观锁更新条目；revision 不一致返回 409。"""
    return item_view(await service.update_item(session, owner, item_id, payload))


@router.delete("/items/{item_id}", status_code=204, summary="删除保险箱条目")
async def delete_vault_item(
    item_id: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """删除指定条目，需要 `?confirm=true`；返回 204。"""
    await service.delete_item(session, owner, item_id)
    return Response(status_code=204)
