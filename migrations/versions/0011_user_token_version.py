"""Add a per-user access-token version for immediate session revocation.

Revision ID: 0011_user_token_version
Revises: 0010_password_reset_tokens
"""
from __future__ import annotations

from alembic import op

revision = "0011_user_token_version"
down_revision = "0010_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0;"
    )


def downgrade() -> None:
    # Keep the column in place during rollback so existing signed access tokens
    # continue to have a stable comparison field.
    pass
