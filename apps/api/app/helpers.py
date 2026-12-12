from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from app.db import DBConnection
from contracts import CloudEvent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def is_past(ts: Any) -> bool:
    """True when a DB timestamp (datetime object on PG, ISO text on SQLite) is in the past."""
    if ts is None:
        return False
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    else:
        raw = str(ts).strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return False
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt <= datetime.now(timezone.utc)


def iso_ts(value: Any) -> str:
    """DB timestamp as ISO 8601 text.

    psycopg returns TIMESTAMPTZ columns as datetime objects and str() on those
    yields 'YYYY-MM-DD HH:MM:SS+00:00' (a space, no T), which is not ISO 8601
    and parses inconsistently in browsers. SQLite already stores ISO text.
    """
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def iso_utc(value: Any) -> str:
    """Normalize a datetime response field to UTC ISO 8601 with a Z suffix.
    psycopg returns datetimes whose isoformat carries a '+HH:MM' offset, and a
    '+' decodes to a space in a URL query. SQLite already stores timestamps as
    this exact text. Pagination cursors use main._encode_ts_cursor instead; this
    is only for response fields."""
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def utc_after(hours: float = 24, seconds: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours, seconds=seconds)).isoformat().replace("+00:00", "Z")


def dump_model(model: Any) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def dump_model_json(model: Any) -> str:
    if hasattr(model, "model_dump_json"):
        return model.model_dump_json()
    return model.json()


def parse_json_field(value: Any, default: Any = None) -> Any:
    if value is None:
        return {} if default is None else default
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)


def json_param(value: Any) -> Any:
    """Bind-safe JSON column value: PG returns JSONB already parsed (dict/list), which psycopg cannot bind back as a parameter."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def hash_payload(payload: Any) -> str:
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


AUDIT_OUTCOMES = ("success", "denied", "failed")
_OUTCOME_ALIASES = {"failure": "failed", "fail": "failed", "error": "failed", "ok": "success", "succeeded": "success", "forbidden": "denied", "blocked": "denied"}


def normalize_audit_outcome(outcome: Any) -> str:
    """audit_events.outcome is CHECK (success, denied, failed). Map near-miss spellings, and anything else to failed,
    so a wrong word can never raise CheckViolation and lose the audit row."""
    o = str(outcome or "").strip().lower()
    if o in AUDIT_OUTCOMES:
        return o
    return _OUTCOME_ALIASES.get(o, "failed")


def record_audit_event(
    conn: DBConnection,
    *,
    tenant_id: str,
    actor_type: str,
    actor_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    correlation_id: str | None = None,
    trace_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> str:
    event_id = str(uuid4())
    outcome = normalize_audit_outcome(outcome)
    if actor_id is not None:
        try:
            actor_id = str(UUID(str(actor_id)))
        except (ValueError, AttributeError):
            # audit_events.actor_id is a UUID column: "null", "None" or a name must not reach it (InvalidTextRepresentation).
            metadata = {**(metadata or {}), "actor_ref": str(actor_id)[:80]}
            actor_id = None
    if resource_id is not None:
        try:
            resource_id = str(UUID(str(resource_id)))
        except (ValueError, AttributeError):
            # audit_events.resource_id is a UUID column; keep non-UUID identifiers (for example tool names) in metadata.
            metadata = {**(metadata or {}), "resource_ref": str(resource_id)}
            resource_id = None
    from app.audit_chain import commit_link, compute_entry_hash, next_link

    metadata_json = json.dumps(metadata or {}, ensure_ascii=False)
    occurred_at = utc_now()
    seq, prev_hash = next_link(conn, tenant_id)
    entry_hash = compute_entry_hash(
        tenant_id=tenant_id,
        seq=seq,
        prev_hash=prev_hash,
        event_id=event_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=correlation_id,
        trace_id=trace_id,
        metadata=metadata_json,
        chain_ts=occurred_at,
    )
    conn.execute(
        """
        INSERT INTO audit_events
            (id, tenant_id, actor_type, actor_id, action, resource_type, resource_id, outcome, correlation_id, trace_id, metadata, occurred_at,
             chain_seq, prev_hash, entry_hash, chain_ts)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            tenant_id,
            actor_type,
            actor_id,
            action,
            resource_type,
            resource_id,
            outcome,
            correlation_id,
            trace_id,
            metadata_json,
            occurred_at,
            seq,
            prev_hash,
            entry_hash,
            occurred_at,
        ),
    )
    commit_link(conn, tenant_id, entry_hash)
    return event_id


def enqueue_outbox_event(
    conn: DBConnection,
    *,
    tenant_id: str,
    source: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    correlation_id: str,
    data: dict[str, Any],
    aggregate_version: int = 1,
) -> str:
    event = CloudEvent(
        source=source,
        type=event_type,
        subject=f"{aggregate_type}/{aggregate_id}",
        tenantid=tenant_id,
        correlationid=correlation_id,
        data=data,
    )
    now = utc_now()
    conn.execute(
        """
        INSERT INTO outbox_events
            (id, tenant_id, event_type, aggregate_type, aggregate_id, aggregate_version, correlation_id, payload, attempts, next_attempt_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            event.id,
            tenant_id,
            event_type,
            aggregate_type,
            aggregate_id,
            aggregate_version,
            correlation_id,
            dump_model_json(event),
            now,
            now,
        ),
    )
    return event.id


def get_idempotency_record(
    conn: DBConnection,
    *,
    tenant_id: str,
    idempotency_key: str,
) -> Any | None:
    row = conn.execute(
        "SELECT * FROM idempotency_records WHERE tenant_id = ? AND idempotency_key = ?",
        (tenant_id, idempotency_key),
    ).fetchone()
    if row is not None and is_past(row["expires_at"]):
        # Expired records must neither replay a stale response nor block re-saving (UNIQUE tenant_id+key).
        conn.execute(
            "DELETE FROM idempotency_records WHERE tenant_id = ? AND idempotency_key = ?",
            (tenant_id, idempotency_key),
        )
        return None
    return row


def save_idempotency_record(
    conn: DBConnection,
    *,
    tenant_id: str,
    idempotency_key: str,
    method: str,
    path: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO idempotency_records
            (id, tenant_id, idempotency_key, method, path, request_hash, response_status, response_body, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid4()),
            tenant_id,
            idempotency_key,
            method,
            path,
            request_hash,
            response_status,
            json.dumps(response_body, ensure_ascii=False),
            utc_after(24),
            utc_now(),
        ),
    )


def require_uuid(value: Any, field: str) -> str:
    """Return value as a canonical UUID string or raise 400.

    id columns are UUID on PG: passing malformed text into a WHERE against one
    raises 'invalid input syntax' and surfaces as a 500. SQLite silently
    accepts any text, so this only bit in production. Validate at the edge.
    """
    from app.deps import ApiError

    try:
        return str(UUID(str(value).strip()))
    except (ValueError, AttributeError):
        raise ApiError(400, "VALIDATION_ERROR", f"{field} must be a valid UUID")


def _encode_ts_cursor(ts: Any, row_id: Any = None) -> str:
    """URL-safe composite "<ts>|<id>" cursor (or bare "<ts>" when row_id is None).

    A raw "+" in a query string decodes as a space, which breaks timestamptz
    comparisons on Postgres, so the cursor is emitted base64url-encoded.
    """
    raw = f"{ts}|{row_id}" if row_id is not None else str(ts)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_ts_cursor(cursor: str) -> str:
    """Accept the URL-safe cursor plus the legacy raw "<ts>|<id>" and bare-ts forms."""
    if "|" in cursor or ":" in cursor:
        return cursor
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode()).decode()
    except Exception:
        return cursor
    return decoded if ("|" in decoded or ":" in decoded) else cursor
