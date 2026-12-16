"""Phone control ops 13/14: command timeouts/expiry + approval policy columns.

Adds timeout_seconds/expires_at (queue + ack timeouts) and the approval
decision fields to device_commands, and widens the status CHECK with
'pending_approval', 'expired' and 'rejected'. Additive only.

Revision ID: 0024_device_command_policy
Revises: 0023_device_pairing
"""
from __future__ import annotations

from alembic import op

revision = "0024_device_command_policy"
down_revision = "0023_device_pairing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER NOT NULL DEFAULT 120;
        ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ;
        ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS decision_by UUID REFERENCES users(id) ON DELETE SET NULL;
        ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS decision_at TIMESTAMPTZ;
        ALTER TABLE device_commands ADD COLUMN IF NOT EXISTS decision_reason TEXT;
        UPDATE device_commands SET expires_at = created_at + make_interval(secs => timeout_seconds) WHERE expires_at IS NULL;
        ALTER TABLE device_commands ALTER COLUMN expires_at SET NOT NULL;
        ALTER TABLE device_commands DROP CONSTRAINT IF EXISTS device_commands_status_check;
        ALTER TABLE device_commands ADD CONSTRAINT device_commands_status_check
            CHECK (status IN ('pending_approval', 'queued', 'delivered', 'done', 'failed', 'expired', 'rejected'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE device_commands DROP CONSTRAINT IF EXISTS device_commands_status_check;
        ALTER TABLE device_commands ADD CONSTRAINT device_commands_status_check
            CHECK (status IN ('queued', 'delivered', 'done', 'failed'));
        ALTER TABLE device_commands DROP COLUMN IF EXISTS decision_reason;
        ALTER TABLE device_commands DROP COLUMN IF EXISTS decision_at;
        ALTER TABLE device_commands DROP COLUMN IF EXISTS decision_by;
        ALTER TABLE device_commands DROP COLUMN IF EXISTS expires_at;
        ALTER TABLE device_commands DROP COLUMN IF EXISTS timeout_seconds;
        """
    )
