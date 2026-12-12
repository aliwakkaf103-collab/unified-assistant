"""Add missing PostgreSQL indexes for hot list/lookup queries. Additive only.

The 0001 schema only indexed tasks (status), messages, memory, audit and
outbox. List endpoints order by created_at/updated_at per tenant, and login
looks up memberships by user_id alone (the UNIQUE (tenant_id, user_id)
constraint cannot serve that). Without these, each is a seq scan once a table
grows past a few thousand rows. All statements are IF NOT EXISTS.

Revision ID: 0021_pg_index_gaps
Revises: 0020_scrub_error_detail_secrets
"""
from __future__ import annotations

from alembic import op

revision = "0021_pg_index_gaps"
down_revision = "0020_scrub_error_detail_secrets"
branch_labels = None
depends_on = None

# (index name, table, column spec)
INDEXES = [
    ("idx_memberships_user_status", "tenant_memberships", "(user_id, status)"),
    ("idx_conversations_tenant_updated", "conversations", "(tenant_id, updated_at DESC)"),
    ("idx_projects_tenant_created", "projects", "(tenant_id, created_at DESC)"),
    ("idx_tasks_tenant_created", "tasks", "(tenant_id, created_at DESC)"),
    ("idx_documents_tenant_created", "documents", "(tenant_id, created_at DESC)"),
    ("idx_skills_tenant_created", "skills", "(tenant_id, created_at DESC)"),
    ("idx_skill_runs_tenant_skill_created", "skill_runs", "(tenant_id, skill_id, created_at DESC)"),
    ("idx_approvals_tenant_created", "approval_requests", "(tenant_id, created_at DESC)"),
    ("idx_security_events_tenant_occurred", "security_events", "(tenant_id, occurred_at DESC)"),
    ("idx_mail_deliveries_created", "mail_deliveries", "(created_at DESC)"),
]


def upgrade() -> None:
    for name, table, cols in INDEXES:
        op.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {cols};")


def downgrade() -> None:
    for name, _table, _cols in INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name};")
