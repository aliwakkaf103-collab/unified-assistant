"""Tamper-evident audit log: a per-tenant hash chain over audit_events.

Every audit event written through record_audit_event gets chain_seq (1, 2, 3 ... per tenant),
prev_hash (the previous entry_hash, empty for the first) and entry_hash = sha256 over the event
fields plus prev_hash. The chain head (last seq and hash) lives in audit_chain_heads and is
updated in the same transaction, which also serialises concurrent writers per tenant.

verify_chain recomputes the chain and reports the first break. It detects an edited row, a
deleted or reordered row (seq gap or prev_hash mismatch) and a removed tail (head mismatch).
Events written before the chain existed have a NULL chain_seq and are not covered.
Limit: the hash is unkeyed, so someone who can rewrite the whole table and the head can forge a
new chain. Copy the head hash somewhere else (GET /api/v1/audit/verify returns it) to pin it.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.db import DBConnection

GENESIS = ""


def _canonical_metadata(metadata: Any) -> str:
    if isinstance(metadata, (str, bytes)):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            pass
    return json.dumps(metadata, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def compute_entry_hash(
    *,
    tenant_id: str,
    seq: int,
    prev_hash: str,
    event_id: str,
    actor_type: str,
    actor_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    correlation_id: str | None,
    trace_id: str | None,
    metadata: Any,
    chain_ts: str,
) -> str:
    material = [
        1,
        str(tenant_id),
        int(seq),
        prev_hash or GENESIS,
        str(event_id),
        actor_type,
        None if actor_id is None else str(actor_id),
        action,
        resource_type,
        None if resource_id is None else str(resource_id),
        outcome,
        None if correlation_id is None else str(correlation_id),
        None if trace_id is None else str(trace_id),
        _canonical_metadata(metadata),
        chain_ts,
    ]
    return hashlib.sha256(json.dumps(material, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def next_link(conn: DBConnection, tenant_id: str) -> tuple[int, str]:
    """Claim the next (seq, prev_hash) for the tenant. Locks the head row until the transaction ends."""
    conn.execute(
        "INSERT INTO audit_chain_heads (tenant_id, last_seq, last_hash) VALUES (?, 0, '') ON CONFLICT (tenant_id) DO NOTHING",
        (tenant_id,),
    )
    conn.execute("UPDATE audit_chain_heads SET last_seq = last_seq + 1 WHERE tenant_id = ?", (tenant_id,))
    row = conn.execute("SELECT last_seq, last_hash FROM audit_chain_heads WHERE tenant_id = ?", (tenant_id,)).fetchone()
    return int(row["last_seq"]), str(row["last_hash"] or GENESIS)


def commit_link(conn: DBConnection, tenant_id: str, entry_hash: str) -> None:
    conn.execute("UPDATE audit_chain_heads SET last_hash = ? WHERE tenant_id = ?", (entry_hash, tenant_id))


def verify_chain(conn: DBConnection, tenant_id: str, *, batch: int = 1000) -> dict[str, Any]:
    """Recompute the tenant's chain. Returns ok, checked, head_seq, head_hash, first_break and unchained_rows."""
    head = conn.execute("SELECT last_seq, last_hash FROM audit_chain_heads WHERE tenant_id = ?", (tenant_id,)).fetchone()
    unchained = int(
        conn.execute("SELECT COUNT(*) AS cnt FROM audit_events WHERE tenant_id = ? AND chain_seq IS NULL", (tenant_id,)).fetchone()["cnt"]
    )
    result: dict[str, Any] = {"ok": True, "checked": 0, "head_seq": 0, "head_hash": GENESIS, "first_break": None, "unchained_rows": unchained}
    expected_seq = 1
    prev = GENESIS
    last_seen = 0

    def fail(seq: int, reason: str) -> dict[str, Any]:
        result["ok"] = False
        result["first_break"] = {"seq": seq, "reason": reason}
        return result

    while True:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE tenant_id = ? AND chain_seq IS NOT NULL AND chain_seq > ? ORDER BY chain_seq ASC LIMIT ?",
            (tenant_id, last_seen, batch),
        ).fetchall()
        if not rows:
            break
        for r in rows:
            seq = int(r["chain_seq"])
            if seq != expected_seq:
                return fail(expected_seq, "missing_or_reordered_entry")
            if (r["prev_hash"] or GENESIS) != prev:
                return fail(seq, "prev_hash_mismatch")
            want = compute_entry_hash(
                tenant_id=tenant_id,
                seq=seq,
                prev_hash=prev,
                event_id=r["id"],
                actor_type=r["actor_type"],
                actor_id=r["actor_id"],
                action=r["action"],
                resource_type=r["resource_type"],
                resource_id=r["resource_id"],
                outcome=r["outcome"],
                correlation_id=r["correlation_id"],
                trace_id=r["trace_id"],
                metadata=r["metadata"],
                chain_ts=r["chain_ts"],
            )
            if want != r["entry_hash"]:
                return fail(seq, "entry_modified")
            prev = r["entry_hash"]
            expected_seq += 1
            last_seen = seq
            result["checked"] += 1
    head_seq = int(head["last_seq"]) if head else 0
    head_hash = str(head["last_hash"] or GENESIS) if head else GENESIS
    result["head_seq"], result["head_hash"] = head_seq, head_hash
    if head_seq != result["checked"] or head_hash != prev:
        return fail(result["checked"] + 1, "tail_missing_or_head_mismatch")
    return result
