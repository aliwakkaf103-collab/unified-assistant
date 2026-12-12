"""Add single-use password reset tokens.

Revision ID: 0010_password_reset_tokens
Revises: 0009_tenant_membership_rls
"""
from __future__ import annotations

from alembic import op

revision = "0010_password_reset_tokens"
down_revision = "0009_tenant_membership_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Password reset is account-global, like the users table, not tenant-scoped.
    # Store only a SHA-256 digest; the raw token is sent once and never persisted.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_user_created
            ON password_reset_tokens (user_id, created_at DESC);
        GRANT SELECT, INSERT, UPDATE, DELETE ON password_reset_tokens TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS password_reset_tokens;")
