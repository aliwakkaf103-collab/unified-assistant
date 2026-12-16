"""Add task locking, lease expiration, max_attempts, and retry scheduling for P2 concurrency

Revision ID: 0003_p2_orchestration_locks
Revises: 0002_p1_rls_and_core_tables
Create Date: 2026-11-23
"""
from alembic import op

revision = "0003_p2_orchestration_locks"
down_revision = "0002_p1_rls_and_core_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE tasks
            ADD COLUMN IF NOT EXISTS locked_by TEXT,
            ADD COLUMN IF NOT EXISTS locked_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS lock_expires_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS max_attempts INTEGER NOT NULL DEFAULT 3,
            ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ;

        CREATE INDEX IF NOT EXISTS idx_tasks_claimable
            ON tasks (status, priority ASC, created_at ASC)
            WHERE status IN ('pending', 'queued', 'running', 'retrying');

        CREATE INDEX IF NOT EXISTS idx_tasks_lock_expires
            ON tasks (lock_expires_at)
            WHERE lock_expires_at IS NOT NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS idx_tasks_lock_expires;
        DROP INDEX IF EXISTS idx_tasks_claimable;
        ALTER TABLE tasks
            DROP COLUMN IF EXISTS next_retry_at,
            DROP COLUMN IF EXISTS max_attempts,
            DROP COLUMN IF EXISTS lock_expires_at,
            DROP COLUMN IF EXISTS locked_at,
            DROP COLUMN IF EXISTS locked_by;
        """
    )
