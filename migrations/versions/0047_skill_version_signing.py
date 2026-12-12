"""M6 slice 1: manifest hash and Ed25519 signature on skill versions. Additive only.

Revision ID: 0047_skill_version_signing
Revises: 0046_telegram_channel
"""
from __future__ import annotations

from alembic import op

revision = "0047_skill_version_signing"
down_revision = "0046_telegram_channel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE skill_versions ADD COLUMN IF NOT EXISTS manifest_hash TEXT")
    op.execute("ALTER TABLE skill_versions ADD COLUMN IF NOT EXISTS signature TEXT")
    op.execute("ALTER TABLE skill_versions ADD COLUMN IF NOT EXISTS key_id TEXT")


def downgrade() -> None:
    # Columns hold integrity evidence; downgrade intentionally keeps them.
    pass
