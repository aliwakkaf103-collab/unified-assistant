"""Initial AI Platform v2.0 PostgreSQL schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-20
"""
from pathlib import Path
from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql_path = Path(__file__).resolve().parent.parent / "sql" / "AI_PostgreSQL_Schema_v2_0.sql"
    op.execute(sql_path.read_text(encoding="utf-8"))


def downgrade() -> None:
    tables = [
        "idempotency_records",
        "outbox_events",
        "audit_events",
        "approval_requests",
        "tool_connections",
        "memory_items",
        "messages",
        "conversations",
        "task_dependencies",
        "tasks",
        "agent_instances",
        "agent_definitions",
        "projects",
        "tenant_memberships",
        "users",
        "tenants",
    ]
    for table in tables:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_mutation() CASCADE;")
