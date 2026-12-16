"""Contacts RLS (per-user), mirroring 0027_contact_tags. Additive only.

Every one of the 10 contacts access sites runs in a user-context session and is
already filtered by user_id in SQL (audit: 03_Archive/A30_AI_Executive/docs-history/rls-audit-7-tables.md, repo root), so the
user_isolation policy changes no runtime behavior. The other six unaudited-RLS
tables are intentionally NOT in this migration; their fixes are listed in the audit.

Revision ID: 0036_contacts_rls
Revises: 0035_conversation_state
"""
from __future__ import annotations

from alembic import op

revision = "0036_contacts_rls"
down_revision = "0035_conversation_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # contacts predates the ai_app_user role in some environments; the grant is idempotent.
    # DELETE is needed: DELETE /contacts/{id} removes the row. UPDATE for PATCH.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON contacts TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE contacts ENABLE ROW LEVEL SECURITY;
        ALTER TABLE contacts FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS user_isolation ON contacts;
        CREATE POLICY user_isolation ON contacts
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS user_isolation ON contacts;
        ALTER TABLE contacts NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE contacts DISABLE ROW LEVEL SECURITY;
        """
    )
