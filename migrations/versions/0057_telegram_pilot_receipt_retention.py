"""Bound the active Telegram receipt ledger without forgetting completed updates."""
from alembic import op

revision = "0057_tg_receipt_retention"
down_revision = "0056_telegram_pilot_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # On a busy environment, fail cleanly rather than queue behind webhook traffic.
    # Run this transaction before deploying the new writer, with intake quiesced.
    op.execute("SET LOCAL lock_timeout = '1500ms'")
    op.execute("SET LOCAL statement_timeout = '15s'")
    op.execute("""
        ALTER TABLE telegram_pilot_receipts ADD COLUMN archived_at TIMESTAMPTZ;
        ALTER TABLE telegram_pilot_receipts ADD CONSTRAINT telegram_pilot_archive_complete
            CHECK (archived_at IS NULL OR phase = 'complete');
        CREATE INDEX telegram_pilot_active_receipts ON telegram_pilot_receipts (tenant_id)
            WHERE archived_at IS NULL;
        CREATE INDEX telegram_pilot_archive_candidates
            ON telegram_pilot_receipts (tenant_id, changed_at, receipt_key)
            WHERE archived_at IS NULL AND phase = 'complete';
        REVOKE UPDATE ON telegram_pilot_receipts FROM ai_app_user;
        GRANT UPDATE (phase, changed_at, archived_at) ON telegram_pilot_receipts TO ai_app_user;
    """)


def downgrade() -> None:
    # The previous application can still use the forward schema, but its old
    # count will include archived rows. Never offer destructive downgrade/cleanup.
    raise RuntimeError("Retain the receipt ledger and its archive markers; do not downgrade.")
