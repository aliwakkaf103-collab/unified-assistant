"""Invite codes: controlled registration while the lockdown holds.

Revision ID: 0014_invite_codes
Revises: 0013_email_login_codes
"""
from __future__ import annotations

from alembic import op

revision = "0014_invite_codes"
down_revision = "0013_email_login_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS invite_codes (
            id UUID PRIMARY KEY,
            code_hash TEXT NOT NULL UNIQUE,
            note TEXT NOT NULL DEFAULT '',
            max_uses INTEGER NOT NULL DEFAULT 1,
            uses INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            created_by UUID,
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS invited BOOLEAN NOT NULL DEFAULT FALSE;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS invite_codes;")
