"""Passwordless email-code login: one-time code storage.

Revision ID: 0013_email_login_codes
Revises: 0012_google_signin
"""
from __future__ import annotations

from alembic import op

revision = "0013_email_login_codes"
down_revision = "0012_google_signin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS email_login_codes (
            id UUID PRIMARY KEY,
            email TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMPTZ NOT NULL,
            consumed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_email_login_codes_email ON email_login_codes (email, created_at);")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS email_login_codes;")
