"""M10: record who proposed an incident response (separation of duties). Additive only.

Revision ID: 0048_soc_proposed_by
Revises: 0047_skill_version_signing
"""
from __future__ import annotations

from alembic import op

revision = "0048_soc_proposed_by"
down_revision = "0047_skill_version_signing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE incident_responses ADD COLUMN IF NOT EXISTS proposed_by TEXT")


def downgrade() -> None:
    # Column holds audit evidence; downgrade intentionally keeps it.
    pass
