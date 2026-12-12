"""Per-user notification preferences (on/off per notification type). Additive only.

Revision ID: 0026_notification_prefs
Revises: 0025_skill_versions
"""
from __future__ import annotations

from alembic import op

revision = "0026_notification_prefs"
down_revision = "0025_skill_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notification_prefs (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            notification_type TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, user_id, notification_type)
        );
        """
    )
    # UPDATE is needed: PUT upserts a (tenant, user, type) row with ON CONFLICT DO UPDATE.
    op.execute("GRANT SELECT, INSERT, UPDATE ON notification_prefs TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE notification_prefs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE notification_prefs FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON notification_prefs;
        CREATE POLICY tenant_isolation ON notification_prefs
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS notification_prefs;")
