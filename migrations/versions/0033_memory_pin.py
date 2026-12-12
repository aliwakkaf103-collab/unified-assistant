"""P10: memory_items.pinned (always included in chat context, capped per tenant in code).

P13 needs no schema change: memory_items.expires_at already exists (TIMESTAMPTZ, nullable).
Additive and idempotent; existing rows get pinned = FALSE.

Revision ID: 0033_memory_pin
Revises: 0032_invite_tier
"""
from __future__ import annotations

from alembic import op

revision = "0033_memory_pin"
down_revision = "0032_invite_tier"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE memory_items ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT FALSE;")


def downgrade() -> None:
    # Additive and harmless; keep the column on rollback, like 0011 and 0022.
    pass
