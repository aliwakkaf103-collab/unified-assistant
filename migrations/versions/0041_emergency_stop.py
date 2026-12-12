"""Add tenant_automation_controls: per-tenant owner emergency stop.

One row per tenant. emergency_stopped blocks approval decisions (423) and, at
activation time, requests cancellation of running/retrying tasks, cancels
pending tasks and queued device commands. Ported from the Test_Ai evaluation.

Revision ID: 0041_emergency_stop
Revises: 0040_budget_reservations
"""
from __future__ import annotations

from alembic import op

revision = "0041_emergency_stop"
down_revision = "0040_budget_reservations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_automation_controls (
            tenant_id UUID PRIMARY KEY REFERENCES tenants(id) ON DELETE RESTRICT,
            emergency_stopped BOOLEAN NOT NULL DEFAULT FALSE,
            reason TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        ALTER TABLE tenant_automation_controls ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenant_automation_controls FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON tenant_automation_controls;
        CREATE POLICY tenant_isolation ON tenant_automation_controls
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_automation_controls TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tenant_automation_controls CASCADE;")
