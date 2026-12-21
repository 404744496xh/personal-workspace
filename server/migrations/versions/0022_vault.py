"""保险箱：端到端加密的密码与密钥（服务端只存密文）

Revision ID: 0022_vault
Revises: 0021_api_advanced
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_vault"
down_revision: str | None = "0021_api_advanced"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_vaults",
        sa.Column("owner", sa.String(length=64), primary_key=True),
        sa.Column("kdf", sa.String(length=32), nullable=False, server_default="PBKDF2-SHA256"),
        sa.Column("iterations", sa.Integer(), nullable=False, server_default="600000"),
        sa.Column("salt", sa.String(length=256), nullable=False),
        sa.Column("wrapped_key", sa.Text(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "workspace_vault_items",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_vault_items_owner", "workspace_vault_items", ["owner"])


def downgrade() -> None:
    op.drop_index("ix_workspace_vault_items_owner", table_name="workspace_vault_items")
    op.drop_table("workspace_vault_items")
    op.drop_table("workspace_vaults")
