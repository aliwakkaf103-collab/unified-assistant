"""Add tenant_budget_reservations: atomic check-and-reserve against concurrent task creation.

check_budget_before_execution used to be read-then-check: two concurrent task
creations could both pass and overspend the daily/monthly limit. Reservations
are taken under a row lock on the tenant_budgets row (PostgreSQL SELECT FOR
UPDATE) so the check and the hold are one atomic step. Settled on real usage
(record_actual_usage), released on task cancel, expired after 24h.

Revision ID: 0040_budget_reservations
Revises: 0039_perf_indexes
"""
from __future__ import annotations

from alembic import op

revision = "0040_budget_reservations"
down_revision = "0039_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_budget_reservations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            task_id UUID,
            amount_usd NUMERIC(12, 4) NOT NULL CHECK (amount_usd >= 0),
            status TEXT NOT NULL DEFAULT 'reserved' CHECK (status IN ('reserved', 'settled', 'released')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            settled_at TIMESTAMPTZ
        );

        CREATE INDEX IF NOT EXISTS idx_budget_resv_tenant_status
            ON tenant_budget_reservations (tenant_id, status);

        ALTER TABLE tenant_budget_reservations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenant_budget_reservations FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON tenant_budget_reservations;
        CREATE POLICY tenant_isolation ON tenant_budget_reservations
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_budget_reservations TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tenant_budget_reservations CASCADE;")
