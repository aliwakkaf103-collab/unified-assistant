"""ADR-0002 A07 (S17): invite codes carry the intended access tier.

Additive and nullable. Existing rows get the lowest tier (chat_user) from the
column default; code also treats NULL as chat_user. Existing users are NOT
touched (ADR-0002 backfill is undecided). The CHECK allows NULL so it holds for
every existing row. invite_codes has no RLS today (see 0014); this migration
does not change that.

Revision ID: 0032_invite_tier
Revises: 0031_task_templates
"""
from __future__ import annotations

from alembic import op

revision = "0032_invite_tier"
down_revision = "0031_task_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE invite_codes ADD COLUMN IF NOT EXISTS access_tier TEXT NULL DEFAULT 'chat_user';")
    op.execute("ALTER TABLE invite_codes DROP CONSTRAINT IF EXISTS invite_codes_access_tier_check;")
    op.execute(
        "ALTER TABLE invite_codes ADD CONSTRAINT invite_codes_access_tier_check "
        "CHECK (access_tier IS NULL OR access_tier IN ('super_admin', 'subscriber', 'chat_user')) NOT VALID;"
    )


def downgrade() -> None:
    # Additive and harmless; keep the column on rollback, like 0011 and 0022.
    pass
