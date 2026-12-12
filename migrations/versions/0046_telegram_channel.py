"""M9: Telegram channel link and one-time link codes. Additive.

Revision ID: 0046_telegram_channel
Revises: 0045_monitors
"""
from __future__ import annotations

from alembic import op

revision = "0046_telegram_channel"
down_revision = "0045_monitors"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS telegram_links (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            chat_id TEXT NOT NULL,
            conversation_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_telegram_links_chat ON telegram_links (tenant_id, chat_id);
        CREATE TABLE IF NOT EXISTS telegram_link_codes (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            code_hash TEXT NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_telegram_link_codes_hash ON telegram_link_codes (tenant_id, code_hash);

        GRANT SELECT, INSERT, UPDATE, DELETE ON telegram_links TO ai_app_user;
        ALTER TABLE telegram_links ENABLE ROW LEVEL SECURITY;
        ALTER TABLE telegram_links FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON telegram_links;
        CREATE POLICY tenant_isolation ON telegram_links
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE, DELETE ON telegram_link_codes TO ai_app_user;
        ALTER TABLE telegram_link_codes ENABLE ROW LEVEL SECURITY;
        ALTER TABLE telegram_link_codes FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON telegram_link_codes;
        CREATE POLICY tenant_isolation ON telegram_link_codes
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS telegram_link_codes CASCADE; DROP TABLE IF EXISTS telegram_links CASCADE;")
