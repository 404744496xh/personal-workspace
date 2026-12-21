"""保险箱响应转换：只输出密文与包裹头，不产出任何明文派生字段。"""

from app.core.db import isoformat
from app.modules.vault.models import Vault, VaultItem
from app.modules.vault.schemas import VaultHeaderView, VaultItemView, VaultView


def header_view(row: Vault) -> VaultHeaderView:
    return VaultHeaderView(
        kdf=row.kdf,
        iterations=row.iterations,
        salt=row.salt,
        wrapped_key=row.wrapped_key,
        key_version=row.key_version,
        updated_at=isoformat(row.updated_at) or "",
    )


def item_view(row: VaultItem) -> VaultItemView:
    return VaultItemView(
        id=row.id,
        ciphertext=row.ciphertext,
        revision=row.revision,
        created_at=isoformat(row.created_at) or "",
        updated_at=isoformat(row.updated_at) or "",
    )


def vault_view(row: Vault | None, items: list[VaultItem]) -> VaultView:
    return VaultView(
        initialized=row is not None,
        vault=header_view(row) if row is not None else None,
        items=[item_view(item) for item in items],
    )
