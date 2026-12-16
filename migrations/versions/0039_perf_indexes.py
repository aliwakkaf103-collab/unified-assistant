"""Add three indexes found by EXPLAIN ANALYZE at 150k rows per table (local PG16).

- audit_events (tenant_id, resource_type, resource_id, occurred_at): task timeline and auto-title lookups
  did a parallel seq scan (27 ms at 150k rows, grows linearly).
- memory_items (tenant_id, updated_at DESC) WHERE status = 'active': pinned load and auto-curation
  (ORDER BY updated_at DESC) sorted every active row.
- memory_items (tenant_id, confidence DESC, created_at DESC) WHERE status IN ('active','candidate'):
  /memory/search without filters sorted every row (60 ms at 120k rows).

Revision ID: 0039_perf_indexes
Revises: 0038_drop_duplicate_indexes
"""
from __future__ import annotations

from alembic import op

revision = "0039_perf_indexes"
down_revision = "0038_drop_duplicate_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_tenant_resource ON audit_events (tenant_id, resource_type, resource_id, occurred_at);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_memory_active_updated ON memory_items (tenant_id, updated_at DESC) WHERE status = 'active';"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_memory_live_rank ON memory_items (tenant_id, confidence DESC, created_at DESC) "
        "WHERE status IN ('active', 'candidate');"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_memory_live_rank;")
    op.execute("DROP INDEX IF EXISTS idx_memory_active_updated;")
    op.execute("DROP INDEX IF EXISTS idx_audit_tenant_resource;")
