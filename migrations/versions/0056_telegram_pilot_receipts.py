"""Tenant-scoped digest-only Telegram pilot receipt ledger."""
from alembic import op

revision = "0056_telegram_pilot_receipts"
down_revision = "0055_gmail_draft_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE telegram_pilot_receipts (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            receipt_key TEXT NOT NULL CHECK (receipt_key ~ '^[0-9a-f]{64}$'),
            body_digest TEXT NOT NULL CHECK (body_digest ~ '^[0-9a-f]{64}$'),
            phase TEXT NOT NULL CHECK (phase IN ('pending','admitted','complete')),
            changed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, receipt_key)
        );
        GRANT SELECT, INSERT, UPDATE ON telegram_pilot_receipts TO ai_app_user;
        REVOKE DELETE ON telegram_pilot_receipts FROM ai_app_user;
        ALTER TABLE telegram_pilot_receipts ENABLE ROW LEVEL SECURITY;
        ALTER TABLE telegram_pilot_receipts FORCE ROW LEVEL SECURITY;
        CREATE POLICY telegram_pilot_tenant ON telegram_pilot_receipts
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
    """)


def downgrade() -> None:
    # Forgetting receipts could replay a previously admitted telegram update.
    raise RuntimeError("Disable and retire the isolated pilot before removing its receipt ledger.")
