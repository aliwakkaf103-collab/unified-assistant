"""Audit hash chain: chain columns on audit_events and a per-tenant chain head.

Additive. Existing audit rows keep NULL chain columns and are not covered. audit_events stays
append-only (UPDATE and DELETE remain revoked); the head table is the only mutable part.

Revision ID: 0043_audit_hash_chain
Revises: 0042_device_command_signature
"""
from __future__ import annotations

from alembic import op

revision = "0043_audit_hash_chain"
down_revision = "0042_device_command_signature"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS chain_seq INTEGER;
        ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS prev_hash TEXT;
        ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS entry_hash TEXT;
        ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS chain_ts TEXT;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_audit_chain_seq ON audit_events (tenant_id, chain_seq) WHERE chain_seq IS NOT NULL;

        CREATE TABLE IF NOT EXISTS audit_chain_heads (
            tenant_id UUID PRIMARY KEY REFERENCES tenants(id) ON DELETE RESTRICT,
            last_seq INTEGER NOT NULL DEFAULT 0,
            last_hash TEXT NOT NULL DEFAULT ''
        );

        ALTER TABLE audit_chain_heads ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_chain_heads FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON audit_chain_heads;
        CREATE POLICY tenant_isolation ON audit_chain_heads
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE ON audit_chain_heads TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS audit_chain_heads CASCADE;
        DROP INDEX IF EXISTS uq_audit_chain_seq;
        ALTER TABLE audit_events DROP COLUMN IF EXISTS chain_ts;
        ALTER TABLE audit_events DROP COLUMN IF EXISTS entry_hash;
        ALTER TABLE audit_events DROP COLUMN IF EXISTS prev_hash;
        ALTER TABLE audit_events DROP COLUMN IF EXISTS chain_seq;
        """
    )
