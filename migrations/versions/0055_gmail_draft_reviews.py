"""Draft review proof journal. Stores no draft content and opens no route.

Revision ID: 0055_gmail_draft_reviews
Revises: 0054_user_briefs
"""
from alembic import op

revision = "0055_gmail_draft_reviews"
down_revision = "0054_user_briefs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE gmail_draft_reviews (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            actor_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            request_id TEXT NOT NULL,
            digest TEXT NOT NULL,
            expires_at BIGINT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('pending','started','unknown','verified','not_started')),
            claim_id UUID,
            UNIQUE (tenant_id, actor_id, conversation_id, request_id)
        );
        GRANT SELECT, INSERT, UPDATE ON gmail_draft_reviews TO ai_app_user;
        ALTER TABLE gmail_draft_reviews ENABLE ROW LEVEL SECURITY;
        ALTER TABLE gmail_draft_reviews FORCE ROW LEVEL SECURITY;
        CREATE POLICY tenant_isolation ON gmail_draft_reviews
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS gmail_draft_reviews;")
