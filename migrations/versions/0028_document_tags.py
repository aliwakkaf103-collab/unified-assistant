"""Document tags (tenant-scoped). Additive only.

Revision ID: 0028_document_tags
Revises: 0027_contact_tags
"""
from __future__ import annotations

from alembic import op

revision = "0028_document_tags"
down_revision = "0027_contact_tags"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS document_tags (
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            tag TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (document_id, tag)
        );
        CREATE INDEX IF NOT EXISTS idx_document_tags_tenant_tag ON document_tags(tenant_id, tag);
        """
    )
    # DELETE is needed: PUT /documents/{id}/tags replaces the whole tag set. No UPDATE.
    op.execute("GRANT SELECT, INSERT, DELETE ON document_tags TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE document_tags ENABLE ROW LEVEL SECURITY;
        ALTER TABLE document_tags FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON document_tags;
        CREATE POLICY tenant_isolation ON document_tags
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS document_tags;")
