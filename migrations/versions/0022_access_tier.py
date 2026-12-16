"""ADR-0002 A01: add users.access_tier (chat_user | subscriber | super_admin).

Safe part only. The column defaults to the lowest tier, so every new and every
existing account is chat_user. The only promotion is the platform owner: the
accounts on the owner allowlist (A30_LOCKDOWN_ALLOWED_EMAILS, same default as
app.lockdown). Per-tenant 'owner' memberships are NOT used: every sign-up is
the owner of its own solo tenant, so that would promote everyone.

Revision ID: 0022_access_tier
Revises: 0021_pg_index_gaps
"""
from __future__ import annotations

import os

from alembic import op
import sqlalchemy as sa

revision = "0022_access_tier"
down_revision = "0021_pg_index_gaps"
branch_labels = None
depends_on = None

_DEFAULT_OWNERS = ""  # set A30_LOCKDOWN_ALLOWED_EMAILS when migrating a fresh database


def _owner_emails() -> list[str]:
    raw = os.getenv("A30_LOCKDOWN_ALLOWED_EMAILS", _DEFAULT_OWNERS)
    return sorted({e.strip().lower() for e in raw.split(",") if e.strip()})


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS access_tier TEXT NOT NULL DEFAULT 'chat_user';")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_access_tier_check;")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_access_tier_check "
        "CHECK (access_tier IN ('super_admin', 'subscriber', 'chat_user')) NOT VALID;"
    )
    bind = op.get_bind()
    for email in _owner_emails():
        bind.execute(
            sa.text("UPDATE users SET access_tier = 'super_admin' WHERE lower(email) = :e"),
            {"e": email},
        )


def downgrade() -> None:
    # Keep the column on rollback (additive, harmless), like 0011.
    pass
