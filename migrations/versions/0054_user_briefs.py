"""Unified: per-user daily brief subscriptions. Additive: one new table with tenant RLS.

Revision ID: 0054_user_briefs
Revises: 0053_user_notes
"""
from __future__ import annotations

from alembic import op

revision = "0054_user_briefs"
down_revision = "0053_user_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_briefs (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            hhmm TEXT NOT NULL,
            last_day TEXT DEFAULT '',
            PRIMARY KEY (tenant_id, user_id)
        );

        GRANT SELECT, INSERT, UPDATE, DELETE ON user_briefs TO ai_app_user;
        ALTER TABLE user_briefs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_briefs FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_briefs;
        CREATE POLICY tenant_isolation ON user_briefs
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_briefs;")
