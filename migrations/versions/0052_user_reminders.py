"""Unified: per-user reminders and snooze marker. Additive: two new tables with tenant RLS.

Revision ID: 0052_user_reminders
Revises: 0051_user_model_pins
"""
from __future__ import annotations

from alembic import op

revision = "0052_user_reminders"
down_revision = "0051_user_model_pins"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_reminders (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task TEXT NOT NULL,
            due DOUBLE PRECISION NOT NULL,
            repeat TEXT DEFAULT '',
            ask INTEGER DEFAULT 0,
            sent INTEGER DEFAULT 0,
            claimed DOUBLE PRECISION DEFAULT 0,
            fails INTEGER DEFAULT 0,
            next_retry DOUBLE PRECISION DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_user_reminders_due ON user_reminders (tenant_id, sent, due);

        CREATE TABLE IF NOT EXISTS user_reminder_fired (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task TEXT NOT NULL,
            ts DOUBLE PRECISION NOT NULL,
            PRIMARY KEY (tenant_id, user_id)
        );

        GRANT SELECT, INSERT, UPDATE, DELETE ON user_reminders TO ai_app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON user_reminder_fired TO ai_app_user;
        ALTER TABLE user_reminders ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_reminders FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_reminders;
        CREATE POLICY tenant_isolation ON user_reminders
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        ALTER TABLE user_reminder_fired ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_reminder_fired FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_reminder_fired;
        CREATE POLICY tenant_isolation ON user_reminder_fired
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_reminder_fired; DROP TABLE IF EXISTS user_reminders;")
