"""Plan approval gate (op 11): plan_gates table with RLS and 'pending_approval' task status.

Revision ID: 0030_plan_gate
Revises: 0029_task_reviews
"""
from __future__ import annotations

from alembic import op

revision = "0030_plan_gate"
down_revision = "0029_task_reviews"
branch_labels = None
depends_on = None

_DROP_TASK_STATUS_CHECKS = """
DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint
           WHERE conrelid = 'tasks'::regclass AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%awaiting_approval%'
  LOOP
    EXECUTE format('ALTER TABLE tasks DROP CONSTRAINT %I', c.conname);
  END LOOP;
END $$;
"""


def upgrade() -> None:
    op.execute(_DROP_TASK_STATUS_CHECKS)
    op.execute(
        """
        ALTER TABLE tasks ADD CONSTRAINT tasks_status_check CHECK (
            status IN ('pending', 'queued', 'planning', 'awaiting_approval', 'running', 'retrying', 'verifying',
                       'completed', 'failed', 'cancelled', 'expired', 'blocked', 'pending_approval')
        );
        CREATE TABLE IF NOT EXISTS plan_gates (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            parent_task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'approved', 'rejected')),
            requested_by UUID NOT NULL REFERENCES users(id),
            decided_by UUID REFERENCES users(id),
            decided_at TIMESTAMPTZ,
            reason TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            UNIQUE (parent_task_id)
        );
        """
    )
    # UPDATE is needed: the gate row moves pending -> approved/rejected.
    op.execute("GRANT SELECT, INSERT, UPDATE ON plan_gates TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE plan_gates ENABLE ROW LEVEL SECURITY;
        ALTER TABLE plan_gates FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON plan_gates;
        CREATE POLICY tenant_isolation ON plan_gates
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS plan_gates;")
    op.execute("UPDATE tasks SET status = 'blocked' WHERE status = 'pending_approval';")
    op.execute(_DROP_TASK_STATUS_CHECKS)
    op.execute(
        """
        ALTER TABLE tasks ADD CONSTRAINT tasks_status_check CHECK (
            status IN ('pending', 'queued', 'planning', 'awaiting_approval', 'running', 'retrying', 'verifying',
                       'completed', 'failed', 'cancelled', 'expired', 'blocked')
        );
        """
    )
