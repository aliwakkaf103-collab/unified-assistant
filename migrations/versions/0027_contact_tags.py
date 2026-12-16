"""Contact tags (per-user). Additive only.

Revision ID: 0027_contact_tags
Revises: 0026_notification_prefs
"""
from __future__ import annotations

from alembic import op

revision = "0027_contact_tags"
down_revision = "0026_notification_prefs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_tags (
            contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tag TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (contact_id, tag)
        );
        CREATE INDEX IF NOT EXISTS idx_contact_tags_user_tag ON contact_tags(user_id, tag);
        """
    )
    # DELETE is needed: PUT /contacts/{id}/tags replaces the whole tag set. No UPDATE.
    op.execute("GRANT SELECT, INSERT, DELETE ON contact_tags TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE contact_tags ENABLE ROW LEVEL SECURITY;
        ALTER TABLE contact_tags FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS user_isolation ON contact_tags;
        CREATE POLICY user_isolation ON contact_tags
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS contact_tags;")
