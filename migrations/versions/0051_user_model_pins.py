"""Unified: per-user model pins (Korona /model semantics). Additive: one new table with tenant RLS.

Revision ID: 0051_user_model_pins
Revises: 0050_opportunity_sheets
"""
from __future__ import annotations

from alembic import op

revision = "0051_user_model_pins"
down_revision = "0050_opportunity_sheets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_model_pins (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            model_id TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, user_id)
        );

        GRANT SELECT, INSERT, UPDATE, DELETE ON user_model_pins TO ai_app_user;
        ALTER TABLE user_model_pins ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_model_pins FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_model_pins;
        CREATE POLICY tenant_isolation ON user_model_pins
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_model_pins;")
