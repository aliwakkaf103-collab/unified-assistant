from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence
from uuid import uuid4

from app.config import settings
from app.security import hash_password

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - optional in local SQLite-only dev/test
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]

try:
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - pooling is optional; falls back to per-call connections
    ConnectionPool = None  # type: ignore[assignment,misc]


SQLITE_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'standard',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    token_version INTEGER NOT NULL DEFAULT 0,
    mfa_enabled INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    google_sub TEXT,
    invited INTEGER NOT NULL DEFAULT 0,
    access_tier TEXT NOT NULL DEFAULT 'chat_user',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tenant_memberships (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    owner_id TEXT NOT NULL REFERENCES users(id),
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, key)
);

CREATE TABLE IF NOT EXISTS agent_definitions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft',
    profile TEXT NOT NULL DEFAULT '{}',
    capabilities TEXT NOT NULL DEFAULT '[]',
    policies TEXT NOT NULL DEFAULT '{}',
    max_autonomy_level INTEGER NOT NULL DEFAULT 2,
    approved_by TEXT,
    approved_at TEXT,
    review_note TEXT,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, project_id, key, version)
);

CREATE TABLE IF NOT EXISTS agent_instances (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    definition_id TEXT NOT NULL REFERENCES agent_definitions(id),
    definition_version INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'created',
    autonomy_level INTEGER NOT NULL DEFAULT 1,
    config TEXT NOT NULL DEFAULT '{}',
    last_heartbeat_at TEXT,
    operation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    parent_task_id TEXT,
    assigned_instance_id TEXT,
    created_by TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    task_type TEXT NOT NULL DEFAULT 'general',
    priority INTEGER NOT NULL DEFAULT 3,
    status TEXT NOT NULL DEFAULT 'pending',
    input TEXT NOT NULL DEFAULT '{}',
    plan_json TEXT NOT NULL DEFAULT '{}',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error_detail TEXT,
    budget_max_usd REAL NOT NULL DEFAULT 5.0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    operation_id TEXT NOT NULL,
    deadline_at TEXT,
    locked_by TEXT,
    locked_at TEXT,
    lock_expires_at TEXT,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_retry_at TEXT,
    cancel_requested_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    task_id TEXT NOT NULL REFERENCES tasks(id),
    depends_on_task_id TEXT NOT NULL REFERENCES tasks(id),
    dependency_type TEXT NOT NULL DEFAULT 'finish_to_start',
    created_at TEXT NOT NULL,
    PRIMARY KEY (task_id, depends_on_task_id)
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    title TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL REFERENCES users(id),
    pinned INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    sequence_no INTEGER NOT NULL,
    sender_type TEXT NOT NULL,
    sender_id TEXT,
    content TEXT NOT NULL,
    attachments TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, sequence_no)
);

CREATE TABLE IF NOT EXISTS memory_items (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT,
    subject TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'candidate',
    content TEXT NOT NULL,
    sensitivity TEXT NOT NULL DEFAULT 'internal',
    confidence REAL NOT NULL DEFAULT 0.7,
    source TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT '{}',
    owner_user_id TEXT,
    category TEXT NOT NULL DEFAULT 'fact',
    embedding TEXT,
    embedding_model TEXT NOT NULL DEFAULT '',
    conflict_with_id TEXT,
    supersedes_id TEXT,
    expires_at TEXT,
    pinned INTEGER NOT NULL DEFAULT 0,
    reviewed_by TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_connections (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT,
    provider TEXT NOT NULL,
    name TEXT NOT NULL,
    credential_ref TEXT NOT NULL,
    scopes TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'active',
    last_rotated_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    task_id TEXT,
    agent_instance_id TEXT,
    action_type TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    payload_hash TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    decision_reason TEXT,
    decided_by TEXT,
    decided_at TEXT,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    actor_type TEXT NOT NULL,
    actor_id TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    outcome TEXT NOT NULL,
    correlation_id TEXT,
    trace_id TEXT,
    metadata TEXT NOT NULL DEFAULT '{}',
    occurred_at TEXT NOT NULL,
    chain_seq INTEGER,
    prev_hash TEXT,
    entry_hash TEXT,
    chain_ts TEXT
);

CREATE TABLE IF NOT EXISTS monitors (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    kind TEXT NOT NULL,
    target TEXT NOT NULL,
    interval_minutes INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    last_run_at TEXT,
    last_status INTEGER
);

CREATE TABLE IF NOT EXISTS opportunity_sheets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    total REAL NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_reminders (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    task TEXT NOT NULL,
    due REAL NOT NULL,
    repeat TEXT DEFAULT '',
    ask INTEGER DEFAULT 0,
    sent INTEGER DEFAULT 0,
    claimed REAL DEFAULT 0,
    fails INTEGER DEFAULT 0,
    next_retry REAL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_reminder_fired (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    task TEXT NOT NULL,
    ts REAL NOT NULL,
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS user_notes (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    n INTEGER NOT NULL,
    text TEXT NOT NULL,
    ts REAL NOT NULL,
    PRIMARY KEY (tenant_id, user_id, n)
);

CREATE TABLE IF NOT EXISTS user_briefs (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    hhmm TEXT NOT NULL,
    last_day TEXT DEFAULT '',
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS user_model_pins (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    model_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS telegram_links (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    chat_id TEXT NOT NULL,
    conversation_id TEXT,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS telegram_link_codes (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS web_search_usage (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    day TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, day)
);

CREATE TABLE IF NOT EXISTS audit_chain_heads (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id),
    last_seq INTEGER NOT NULL DEFAULT 0,
    last_hash TEXT NOT NULL DEFAULT ''
);

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only');
END;

CREATE TABLE IF NOT EXISTS outbox_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    event_type TEXT NOT NULL,
    aggregate_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    aggregate_version INTEGER NOT NULL DEFAULT 1,
    correlation_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TEXT NOT NULL,
    published_at TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_records (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    idempotency_key TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_status INTEGER NOT NULL,
    response_body TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    token_hash TEXT NOT NULL UNIQUE,
    family_id TEXT NOT NULL,
    device_id TEXT,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    replaced_by_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    platform TEXT NOT NULL,
    device_name TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    os_version TEXT NOT NULL DEFAULT '',
    capabilities TEXT NOT NULL DEFAULT '{}',
    shizuku_available INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    last_seen_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS device_pairing_codes (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    device_id TEXT NOT NULL REFERENCES devices(id),
    code_hash TEXT NOT NULL,
    created_by TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_device_pairing_codes_hash ON device_pairing_codes(tenant_id, code_hash);

CREATE TABLE IF NOT EXISTS device_tokens (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    device_id TEXT NOT NULL REFERENCES devices(id),
    token_hash TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL DEFAULT 'commands',
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS device_commands (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    device_id TEXT NOT NULL REFERENCES devices(id),
    kind TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued',
    result TEXT,
    timeout_seconds INTEGER NOT NULL DEFAULT 120,
    expires_at TEXT,
    decision_by TEXT,
    decision_at TEXT,
    decision_reason TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    delivered_at TEXT,
    completed_at TEXT,
    signature TEXT
);
CREATE INDEX IF NOT EXISTS idx_device_commands_device ON device_commands(tenant_id, device_id, status);

CREATE TABLE IF NOT EXISTS conversation_reads (
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    last_read_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id, conversation_id)
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contacts_user ON contacts(user_id);

CREATE TABLE IF NOT EXISTS contact_tags (
    contact_id TEXT NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (contact_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_contact_tags_user_tag ON contact_tags(user_id, tag);

CREATE TABLE IF NOT EXISTS chat_attachments (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    data_base64 TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    project_id TEXT,
    owner_id TEXT NOT NULL REFERENCES users(id),
    filename TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    checksum TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    progress_pct INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    error_detail TEXT,
    retention_until TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_tags (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (document_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_document_tags_tenant_tag ON document_tags(tenant_id, tag);

CREATE TABLE IF NOT EXISTS document_chunks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    document_id TEXT NOT NULL REFERENCES documents(id),
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding TEXT,
    page_number INTEGER,
    section_title TEXT,
    embedding_model TEXT NOT NULL DEFAULT '',
    embedding_dim INTEGER NOT NULL DEFAULT 1536,
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE (document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    name TEXT NOT NULL,
    version TEXT NOT NULL DEFAULT '1.0.0',
    description TEXT NOT NULL DEFAULT '',
    manifest TEXT NOT NULL DEFAULT '{}',
    checksum TEXT NOT NULL,
    risk_level TEXT NOT NULL DEFAULT 'medium',
    approval_status TEXT NOT NULL DEFAULT 'draft',
    approved_by TEXT,
    approved_at TEXT,
    owner_user_id TEXT,
    category TEXT NOT NULL DEFAULT 'general',
    visibility TEXT NOT NULL DEFAULT 'private',
    changelog TEXT NOT NULL DEFAULT '',
    last_test_report TEXT NOT NULL DEFAULT '{}',
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, name, version)
);

CREATE TABLE IF NOT EXISTS skill_runs (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    skill_id TEXT NOT NULL REFERENCES skills(id),
    version TEXT NOT NULL,
    triggered_by TEXT NOT NULL REFERENCES users(id),
    status TEXT NOT NULL,
    input_json TEXT NOT NULL DEFAULT '{}',
    output_json TEXT NOT NULL DEFAULT '{}',
    error_detail TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    sandbox_runtime TEXT NOT NULL DEFAULT 'rootless-ephemeral',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_versions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    version_no INTEGER NOT NULL,
    manifest TEXT NOT NULL DEFAULT '{}',
    description TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    manifest_hash TEXT,
    signature TEXT,
    key_id TEXT,
    UNIQUE (skill_id, version_no)
);

CREATE TABLE IF NOT EXISTS task_reviews (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    parent_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    verdict TEXT NOT NULL CHECK (verdict IN ('pass', 'fail')),
    reasons TEXT NOT NULL DEFAULT '[]',
    heuristic INTEGER NOT NULL DEFAULT 0,
    retried INTEGER NOT NULL DEFAULT 0,
    final_state TEXT NOT NULL CHECK (final_state IN ('passed', 'retry_queued', 'review_failed')),
    result_excerpt TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (task_id, attempt)
);

CREATE TABLE IF NOT EXISTS plan_gates (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    parent_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'pending',
    requested_by TEXT NOT NULL REFERENCES users(id),
    decided_by TEXT REFERENCES users(id),
    decided_at TEXT,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (parent_task_id)
);

CREATE TABLE IF NOT EXISTS task_templates (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    created_by TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    title TEXT NOT NULL,
    task_type TEXT NOT NULL DEFAULT 'general',
    priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
    input TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, name)
);

CREATE TABLE IF NOT EXISTS oauth_states (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    provider TEXT NOT NULL,
    state_hash TEXT NOT NULL UNIQUE,
    code_verifier_enc TEXT NOT NULL,
    nonce TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    scopes TEXT NOT NULL DEFAULT '[]',
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invite_codes (
    id TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL UNIQUE,
    note TEXT NOT NULL DEFAULT '',
    max_uses INTEGER NOT NULL DEFAULT 1,
    uses INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    revoked_at TEXT,
    created_by TEXT,
    access_tier TEXT DEFAULT 'chat_user',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_login_codes (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    created_at TEXT NOT NULL
);

-- Mirrors migrations/versions/0015_mail_deliveries.py so the mail rate guard
-- works in SQLite environments (tests, local dev) instead of failing open.
CREATE TABLE IF NOT EXISTS mail_deliveries (
    id TEXT PRIMARY KEY,
    recipient TEXT NOT NULL,
    kind TEXT NOT NULL,
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS oauth_tokens (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    connection_id TEXT NOT NULL REFERENCES tool_connections(id),
    provider TEXT NOT NULL,
    access_token_enc TEXT NOT NULL,
    refresh_token_enc TEXT,
    scopes TEXT NOT NULL DEFAULT '[]',
    expires_at TEXT,
    rotated_at TEXT,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    notification_type TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    payload TEXT NOT NULL DEFAULT '{}',
    read_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_prefs (
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notification_type TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id, notification_type)
);

CREATE TABLE IF NOT EXISTS usage_records (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT,
    project_id TEXT,
    task_id TEXT,
    agent_key TEXT NOT NULL DEFAULT 'general',
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    is_actual INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tenant_budgets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL UNIQUE REFERENCES tenants(id),
    daily_limit_usd REAL NOT NULL DEFAULT 10.0,
    monthly_limit_usd REAL NOT NULL DEFAULT 200.0,
    warn_threshold_pct INTEGER NOT NULL DEFAULT 70,
    critical_threshold_pct INTEGER NOT NULL DEFAULT 90,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tenant_budget_reservations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    task_id TEXT,
    amount_usd REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'reserved',
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_budget_resv_tenant_status ON tenant_budget_reservations (tenant_id, status);

CREATE TABLE IF NOT EXISTS tenant_automation_controls (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id),
    emergency_stopped INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _active_db_url(db_url: str | None = None) -> str:
    return db_url or os.getenv("DATABASE_URL") or settings.database_url


def _is_postgres_url(url: str) -> bool:
    return url.startswith(("postgresql://", "postgres://"))


def _pg_connect_timeout() -> int:
    try:
        return max(1, min(120, int(os.getenv("DB_CONNECT_TIMEOUT_SECONDS", "10"))))
    except ValueError:
        return 10


_POOLS: dict[str, Any] = {}
_POOLS_FAILED: set[str] = set()
_POOLS_LOCK = threading.Lock()


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(os.getenv(name, str(default)))))
    except ValueError:
        return default


def _get_pool(url: str) -> Any | None:
    """Small per-process psycopg pool, or None to use per-call connections.

    Free-tier PostgreSQL caps total connections (~97); a connection per request
    plus the worker exhausts it under any concurrency. Defaults are deliberately
    small (DB_POOL_MAX_SIZE=5 per process). DB_POOL_ENABLED=false disables it.
    If the pool cannot be created we remember that and fall back, never raising.
    """
    if ConnectionPool is None or os.getenv("DB_POOL_ENABLED", "true").lower() in {"0", "false", "no"}:
        return None
    pool = _POOLS.get(url)
    if pool is not None or url in _POOLS_FAILED:
        return pool
    with _POOLS_LOCK:
        pool = _POOLS.get(url)
        if pool is not None or url in _POOLS_FAILED:
            return pool
        try:
            max_size = _env_int("DB_POOL_MAX_SIZE", 5, 1, 50)
            min_size = min(_env_int("DB_POOL_MIN_SIZE", 1, 0, 50), max_size)
            kwargs: dict[str, Any] = {"row_factory": dict_row}
            if "connect_timeout" not in url:
                kwargs["connect_timeout"] = _pg_connect_timeout()
            pool = ConnectionPool(
                url,
                min_size=min_size,
                max_size=max_size,
                timeout=_env_int("DB_POOL_TIMEOUT_SECONDS", 30, 1, 300),
                max_idle=_env_int("DB_POOL_MAX_IDLE_SECONDS", 300, 10, 3600),
                kwargs=kwargs,
                check=ConnectionPool.check_connection,  # drop connections the server closed while idle
                open=False,
            )
            pool.open(wait=False)  # never block startup on the database being up
        except Exception as exc:  # pragma: no cover - exercised via fake in tests
            _POOLS_FAILED.add(url)
            logging.getLogger("a30.api").warning("db pool disabled, using direct connections: %s", type(exc).__name__)
            return None
        _POOLS[url] = pool
        return pool


def close_pools() -> None:
    with _POOLS_LOCK:
        pools = list(_POOLS.values())
        _POOLS.clear()
        _POOLS_FAILED.clear()
    for pool in pools:
        try:
            pool.close()
        except Exception:  # pragma: no cover
            pass


def _sqlite_path(url: str) -> str:
    if url.startswith("sqlite:///"):
        return url.removeprefix("sqlite:///")
    raise ValueError(f"Unsupported SQLite DATABASE_URL: {url}")


def _translate_qmark_to_pyformat(sql: str) -> str:
    """Convert SQLite '?' placeholders to PostgreSQL '%s' outside single-quoted literals."""
    out: list[str] = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            in_quote = not in_quote
            out.append(ch)
        elif ch == "?" and not in_quote:
            out.append("%s")
        elif ch == "%":
            out.append("%%")  # a literal percent (e.g. LIKE '%x%') must be escaped for psycopg once params are passed
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DBConnection:
    """Unified DB connection wrapper supporting PostgreSQL (with RLS) and SQLite."""

    def __init__(self, raw_conn: Any, dialect: str) -> None:
        self._conn = raw_conn
        self.dialect = dialect
        self._user_context: str | None = None
        self._tenant_context: str | None = None
        self._pool: Any = None
        self._closed = False

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> Any:
        if self.dialect == "postgresql":
            pg_sql = _translate_qmark_to_pyformat(sql)
            return self._conn.execute(pg_sql, params or ())
        return self._conn.execute(sql, params or ())

    def executescript(self, sql: str) -> None:
        if self.dialect == "postgresql":
            self._conn.execute(sql)
        else:
            self._conn.executescript(sql)

    def set_user_context(self, user_id: str) -> None:
        """Restrict pre-tenant membership discovery to the authenticated user."""
        self._user_context = str(user_id)
        if self.dialect == "postgresql":
            if os.getenv("POSTGRES_ENFORCE_APP_ROLE", "true").lower() == "true":
                self._conn.execute("SET LOCAL ROLE ai_app_user")
            self._conn.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id),))

    def set_tenant_context(self, tenant_id: str) -> None:
        self._tenant_context = str(tenant_id)
        if self.dialect == "postgresql":
            if os.getenv("POSTGRES_ENFORCE_APP_ROLE", "true").lower() == "true":
                self._conn.execute("SET LOCAL ROLE ai_app_user")
            self._conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))

    def _restore_context(self) -> None:
        """Re-apply transaction-local role/GUCs. SET LOCAL and set_config(..., true) end with each transaction."""
        if self.dialect != "postgresql":
            return
        if self._user_context is not None:
            self.set_user_context(self._user_context)
        if self._tenant_context is not None:
            self.set_tenant_context(self._tenant_context)

    def commit(self) -> None:
        self._conn.commit()
        self._restore_context()

    def rollback(self) -> None:
        self._conn.rollback()
        try:
            self._restore_context()
        except Exception:  # pragma: no cover - never mask the error that caused the rollback
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        pool, self._pool = self._pool, None
        if pool is not None:
            # commit() re-applies SET LOCAL role/GUCs, which opens a new transaction, so the
            # connection is INTRANS here. Roll it back ourselves (dropping the role/GUCs)
            # so the pool sees an idle connection instead of logging a warning per request.
            try:
                self._conn.rollback()
            except Exception:  # pragma: no cover - the pool discards a broken connection
                pass
            pool.putconn(self._conn)
            return
        self._conn.close()


def get_connection(db_url: str | None = None, *, pooled: bool = True) -> DBConnection:
    url = _active_db_url(db_url)
    app_env = os.getenv("APP_ENV", settings.app_env).lower()

    if _is_postgres_url(url):
        if psycopg is None:
            raise RuntimeError("psycopg is required for PostgreSQL connections. Install psycopg[binary].")
        pool = _get_pool(url) if pooled else None
        if pool is not None:
            raw = pool.getconn()  # raises PoolTimeout rather than opening unbounded connections
            conn = DBConnection(raw, dialect="postgresql")
            conn._pool = pool
            return conn
        kwargs: dict[str, Any] = {"row_factory": dict_row}
        if "connect_timeout" not in url:
            # Without a timeout an unreachable database hangs every request (and
            # /readyz) until the OS gives up (minutes). Fail fast instead.
            kwargs["connect_timeout"] = _pg_connect_timeout()
        raw = psycopg.connect(url, **kwargs)
        return DBConnection(raw, dialect="postgresql")

    if app_env == "production":
        raise RuntimeError("SQLite is forbidden in production. Configure a PostgreSQL DATABASE_URL.")

    path = _sqlite_path(url)
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(path, check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON;")
    return DBConnection(raw, dialect="sqlite")


def active_tenant_ids() -> list[str]:
    """Read the tenant directory; callers must scope all tenant-data queries separately."""
    with db_session() as conn:
        return [str(row["id"]) for row in conn.execute(
            "SELECT id FROM tenants WHERE status = 'active' ORDER BY id"
        ).fetchall()]


@contextmanager
def db_session(db_url: str | None = None, *, tenant_id: str | None = None, pooled: bool = True,
               postgres_read_committed: bool = False) -> Iterator[DBConnection]:
    conn = get_connection(db_url, pooled=pooled)
    try:
        if postgres_read_committed:
            if conn.dialect != "postgresql":
                raise RuntimeError("The requested isolation is PostgreSQL-only")
            # Must be the first transaction SQL, before even the tenant context.
            # A writer waiting on its advisory lock needs a fresh snapshot after
            # acquiring it, regardless of ambient cluster/session defaults.
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        if tenant_id:
            conn.set_tenant_context(tenant_id)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_url: str | None = None) -> None:
    url = _active_db_url(db_url)
    if _is_postgres_url(url):
        # PostgreSQL schema is managed by Alembic migrations; only verify connectivity & optional dev seed
        with db_session(url) as conn:
            conn.execute("SELECT 1").fetchone()
            if os.getenv("APP_ENV", settings.app_env).lower() == "development":
                _seed_defaults(conn)
        return

    with db_session(url) as conn:
        conn.executescript(SQLITE_DDL)
        from app.gmail_draft_review import SQLITE_DDL as GMAIL_DRAFT_REVIEW_DDL

        conn.executescript(GMAIL_DRAFT_REVIEW_DDL)
        # Apply additive compatibility changes to existing local SQLite databases.
        user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "token_version" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
        if "access_tier" not in user_columns:
            # ADR-0002 A01: new column defaults to the lowest tier; only the allowlisted owner is promoted.
            conn.execute("ALTER TABLE users ADD COLUMN access_tier TEXT NOT NULL DEFAULT 'chat_user'")
            from app.lockdown import allowed_emails

            for owner_email in allowed_emails():
                conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE lower(email) = ?", (owner_email,))
        conv_columns = {row["name"] for row in conn.execute("PRAGMA table_info(conversations)").fetchall()}
        if conv_columns and "pinned" not in conv_columns:
            conn.execute("ALTER TABLE conversations ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
        if conv_columns and "deleted_at" not in conv_columns:
            conn.execute("ALTER TABLE conversations ADD COLUMN deleted_at TEXT")
        cmd_columns = {row["name"] for row in conn.execute("PRAGMA table_info(device_commands)").fetchall()}
        if cmd_columns and "signature" not in cmd_columns:
            conn.execute("ALTER TABLE device_commands ADD COLUMN signature TEXT")
        audit_columns = {row["name"] for row in conn.execute("PRAGMA table_info(audit_events)").fetchall()}
        if audit_columns and "chain_seq" not in audit_columns:
            for col in ("chain_seq INTEGER", "prev_hash TEXT", "entry_hash TEXT", "chain_ts TEXT"):
                conn.execute(f"ALTER TABLE audit_events ADD COLUMN {col}")
        memory_columns = {row["name"] for row in conn.execute("PRAGMA table_info(memory_items)").fetchall()}
        if memory_columns and "pinned" not in memory_columns:
            conn.execute("ALTER TABLE memory_items ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
        invite_columns = {row["name"] for row in conn.execute("PRAGMA table_info(invite_codes)").fetchall()}
        if invite_columns and "access_tier" not in invite_columns:
            # S17: nullable; NULL is read as the lowest tier.
            conn.execute("ALTER TABLE invite_codes ADD COLUMN access_tier TEXT DEFAULT 'chat_user'")
        # Wave 7 (0035): task comments + per-user server-side settings.
        conn.execute(
            '''CREATE TABLE IF NOT EXISTS task_comments (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                task_id TEXT NOT NULL REFERENCES tasks(id),
                author_id TEXT NOT NULL REFERENCES users(id),
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            )'''
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_task_comments_task ON task_comments (tenant_id, task_id, created_at)")
        conn.execute(
            '''CREATE TABLE IF NOT EXISTS user_settings (
                user_id TEXT NOT NULL REFERENCES users(id),
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, key)
            )'''
        )
        # M7 slice 1 (0037): evaluations, structured agent messages, supervisor findings.
        conn.execute(
            '''CREATE TABLE IF NOT EXISTS agent_evaluations (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                definition_id TEXT NOT NULL REFERENCES agent_definitions(id),
                definition_version INTEGER NOT NULL,
                suite TEXT NOT NULL,
                score REAL NOT NULL,
                passed INTEGER NOT NULL,
                evidence TEXT NOT NULL DEFAULT '{}',
                created_by TEXT NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL
            )'''
        )
        conn.execute(
            '''CREATE TABLE IF NOT EXISTS agent_messages (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                task_id TEXT NOT NULL REFERENCES tasks(id),
                correlation_id TEXT NOT NULL,
                sender_instance_id TEXT,
                recipient_instance_id TEXT,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL DEFAULT '{}',
                confidence REAL,
                created_at TEXT NOT NULL
            )'''
        )
        conn.execute(
            '''CREATE TABLE IF NOT EXISTS supervisor_findings (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                task_id TEXT NOT NULL REFERENCES tasks(id),
                kind TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                resolved_at TEXT
            )'''
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_supervisor_open ON supervisor_findings (task_id, kind) WHERE resolved_at IS NULL")
        if os.getenv("APP_ENV", settings.app_env).lower() in {"development", "test"}:
            _seed_defaults(conn)


def _seed_defaults(conn: DBConnection) -> None:
    existing = conn.execute("SELECT COUNT(*) AS cnt FROM tenants").fetchone()["cnt"]
    if existing > 0:
        return
    now = utc_now()
    t1 = str(uuid4())
    t2 = str(uuid4())
    u1 = str(uuid4())
    u2 = str(uuid4())
    conn.execute(
        "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (t1, "default", "Default Workspace", "enterprise", "active", now, now),
    )
    conn.execute(
        "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (t2, "acme", "Acme Corp", "standard", "active", now, now),
    )
    conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (u1, "owner@ai-platform.local", "Platform Owner", hash_password("Admin123!"), bool(1) if conn.dialect == "postgresql" else 1, "active", now, now),
    )
    conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = ?", (u1,))
    conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (u2, "user@acme.local", "Acme Admin", hash_password("Acme123!"), bool(0) if conn.dialect == "postgresql" else 0, "active", now, now),
    )
    conn.execute(
        "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid4()), t1, u1, "owner", "active", now),
    )
    conn.execute(
        "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid4()), t2, u2, "admin", "active", now),
    )

    # Set tenant context for RLS-protected tables before seeding default tenant resources
    conn.set_tenant_context(t1)
    p1 = str(uuid4())
    conn.execute(
        "INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (p1, t1, u1, "core-mvp", "المشروع التأسيسي", "مساحة العمل الافتراضية لمنصة الوكلاء", "active", now, now),
    )
    conn.execute(
        "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(uuid4()), t1, p1, "المحادثة الأولى", u1, now, now),
    )
    conn.execute(
        "INSERT INTO tool_connections (id, tenant_id, project_id, provider, name, credential_ref, scopes, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (str(uuid4()), t1, p1, "openai", "Primary Model Gateway", "env://OPENAI_API_KEY", json.dumps(["generate", "embed"]), "active", now, now),
    )

SQLITE_DDL += """
CREATE TABLE IF NOT EXISTS authorized_assets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    asset_type TEXT NOT NULL,
    identifier TEXT NOT NULL,
    display_name TEXT NOT NULL,
    owner_id TEXT NOT NULL REFERENCES users(id),
    authorization_proof TEXT NOT NULL,
    scope_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    authorized_until TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, asset_type, identifier)
);

CREATE TABLE IF NOT EXISTS detection_rules (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    rule_key TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    severity TEXT NOT NULL,
    mitre_tactic TEXT NOT NULL DEFAULT '',
    mitre_technique TEXT NOT NULL DEFAULT '',
    condition_json TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, rule_key, version)
);

CREATE TABLE IF NOT EXISTS security_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    asset_id TEXT NOT NULL REFERENCES authorized_assets(id),
    user_id TEXT,
    session_id TEXT,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    mitre_tactic TEXT NOT NULL DEFAULT '',
    mitre_technique TEXT NOT NULL DEFAULT '',
    raw_summary TEXT NOT NULL,
    normalized_json TEXT NOT NULL DEFAULT '{}',
    occurred_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS security_incidents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    asset_id TEXT NOT NULL REFERENCES authorized_assets(id),
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'detected',
    summary TEXT NOT NULL,
    evidence_event_ids TEXT NOT NULL DEFAULT '[]',
    timeline_json TEXT NOT NULL DEFAULT '[]',
    response_plan_json TEXT NOT NULL DEFAULT '[]',
    executive_brief TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_responses (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    incident_id TEXT NOT NULL REFERENCES security_incidents(id),
    action_type TEXT NOT NULL,
    target_ref TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval',
    approval_id TEXT,
    proposed_by TEXT,
    executed_by TEXT,
    executed_at TEXT,
    result_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
    
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_user_created
    ON password_reset_tokens (user_id, created_at DESC);

"""
