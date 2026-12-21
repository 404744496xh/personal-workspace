"""保险箱业务：只做密文条目的存取与版本控制。

刻意不引用 AI、RAG、搜索、报告与备份模块，保证保险箱数据没有服务端出口。
"""

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import ApiError
from app.modules.vault.models import Vault, VaultItem
from app.modules.vault.schemas import (
    VaultItemCreateRequest,
    VaultItemUpdateRequest,
    VaultKeyRequest,
    VaultRestoreRequest,
)

MAX_ITEMS_PER_VAULT = 5000


async def get_vault(session: AsyncSession, owner: str) -> Vault | None:
    return await session.get(Vault, owner)


async def list_items(session: AsyncSession, owner: str) -> list[VaultItem]:
    rows = await session.scalars(
        select(VaultItem)
        .where(VaultItem.owner == owner)
        .order_by(VaultItem.updated_at.desc(), VaultItem.id.asc())
    )
    return list(rows)


async def setup(session: AsyncSession, owner: str, payload: VaultKeyRequest) -> Vault:
    if await get_vault(session, owner) is not None:
        raise ApiError.conflict("保险箱已初始化")
    row = Vault(
        owner=owner,
        kdf=payload.kdf,
        iterations=payload.iterations,
        salt=payload.salt,
        wrapped_key=payload.wrapped_key,
        key_version=payload.key_version,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise ApiError.conflict("保险箱已初始化") from error
    await session.refresh(row)
    return row


async def update_key(session: AsyncSession, owner: str, payload: VaultKeyRequest) -> Vault:
    row = await get_vault(session, owner)
    if row is None:
        raise ApiError.not_found()
    row.kdf = payload.kdf
    row.iterations = payload.iterations
    row.salt = payload.salt
    row.wrapped_key = payload.wrapped_key
    row.key_version = payload.key_version
    row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return row


async def create_item(
    session: AsyncSession, owner: str, payload: VaultItemCreateRequest
) -> VaultItem:
    if await get_vault(session, owner) is None:
        raise ApiError.bad_request("请先初始化保险箱")
    existing = await session.get(VaultItem, payload.id)
    if existing is not None:
        raise ApiError.conflict("条目已存在")
    count = await session.scalar(
        select(func.count()).select_from(VaultItem).where(VaultItem.owner == owner)
    )
    if (count or 0) >= MAX_ITEMS_PER_VAULT:
        raise ApiError.bad_request("保险箱条目数量已达上限")
    row = VaultItem(owner=owner, id=payload.id, ciphertext=payload.ciphertext, revision=1)
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise ApiError.conflict("条目已存在") from error
    await session.refresh(row)
    return row


async def update_item(
    session: AsyncSession,
    owner: str,
    item_id: str,
    payload: VaultItemUpdateRequest,
) -> VaultItem:
    row = await session.get(VaultItem, item_id)
    if row is None or row.owner != owner:
        raise ApiError.not_found()
    if row.revision != payload.expected_revision:
        raise ApiError.conflict("条目已在其他页面修改，请锁定后重新进入")
    row.ciphertext = payload.ciphertext
    row.revision += 1
    row.updated_at = utcnow()
    await session.commit()
    await session.refresh(row)
    return row


async def restore(
    session: AsyncSession, owner: str, payload: VaultRestoreRequest
) -> tuple[Vault, list[VaultItem]]:
    """整库恢复加密备份：替换密钥头与全部条目，同一事务内完成避免半成品状态。"""
    items = payload.items
    if len(items) > MAX_ITEMS_PER_VAULT:
        raise ApiError.bad_request("备份条目数量超过上限")
    ids = [item.id for item in items]
    if len(ids) != len(set(ids)):
        raise ApiError.bad_request("备份中存在重复条目")

    now = utcnow()
    row = await session.get(Vault, owner)
    if row is None:
        row = Vault(owner=owner)
        session.add(row)
    row.kdf = payload.vault.kdf
    row.iterations = payload.vault.iterations
    row.salt = payload.vault.salt
    row.wrapped_key = payload.vault.wrapped_key
    row.key_version = payload.vault.key_version
    row.updated_at = now

    await session.execute(delete(VaultItem).where(VaultItem.owner == owner))
    rows = [
        VaultItem(
            owner=owner,
            id=item.id,
            ciphertext=item.ciphertext,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        for item in items
    ]
    session.add_all(rows)
    await session.commit()
    return row, rows


async def delete_item(session: AsyncSession, owner: str, item_id: str) -> None:
    row = await session.get(VaultItem, item_id)
    if row is None or row.owner != owner:
        raise ApiError.not_found()
    await session.execute(
        delete(VaultItem).where(VaultItem.id == item_id, VaultItem.owner == owner)
    )
    await session.commit()
