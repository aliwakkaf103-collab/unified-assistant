"""Unified: per-user notes. Additive: one new table with tenant RLS.

Revision ID: 0053_user_notes
Revises: 0052_user_reminders
"""
from __future__ import annotations

from alembic import op

revision = "0053_user_notes"
down_revision = "0052_user_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_notes (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            n INTEGER NOT NULL,
            text TEXT NOT NULL,
            ts DOUBLE PRECISION NOT NULL,
            PRIMARY KEY (tenant_id, user_id, n)
        );

        GRANT SELECT, INSERT, UPDATE, DELETE ON user_notes TO ai_app_user;
        ALTER TABLE user_notes ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_notes FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_notes;
        CREATE POLICY tenant_isolation ON user_notes
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_notes;")
