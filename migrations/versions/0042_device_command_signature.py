"""Add device_commands.signature: Ed25519 signature the server puts on each queued command.

Additive and nullable. Rows queued before this migration, or while
A30_DEVICE_SIGNING_KEY is unset, keep a NULL signature.

Revision ID: 0042_device_command_signature
Revises: 0041_emergency_stop
"""
from __future__ import annotations

from alembic import op

revision = "0042_device_command_signature"
down_revision = "0041_emergency_stop"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS signature TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE device_commands DROP COLUMN IF EXISTS signature")
