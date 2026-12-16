"""Conservative sweep of long-expired credential and replay rows.

Deletes only rows whose expires_at is older than a safety margin (default 14 days),
so nothing that can still be used, retried or investigated right after expiry is touched.
Rows that are merely used or revoked but not yet expired are left alone (refresh-token
reuse detection reads them). Each table is capped per run, so a first run on a big
table cannot hold a long lock. dry_run only counts.

Tables: refresh_tokens, oauth_states, idempotency_records (tenant RLS, swept per tenant),
email_login_codes, password_reset_tokens (no RLS, swept once).
"""
from __future__ import annotations

from app.envutil import env_int
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import db_session

MARGIN_DAYS = env_int("A30_CREDENTIAL_SWEEP_MARGIN_DAYS", 14, 1)
BATCH_LIMIT = 5000
TENANT_TABLES = ("refresh_tokens", "oauth_states", "idempotency_records")
GLOBAL_TABLES = ("email_login_codes", "password_reset_tokens")


def _sweep_table(conn: Any, table: str, cutoff: str, dry_run: bool) -> int:
    if dry_run:
        row = conn.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE expires_at < ?", (cutoff,)).fetchone()  # nosec B608 - table is one of the fixed TENANT_TABLES/GLOBAL_TABLES constants; limit is an int constant
        return min(int(row["n"]), BATCH_LIMIT)
    return int(
        conn.execute(
            f"DELETE FROM {table} WHERE id IN (SELECT id FROM {table} WHERE expires_at < ? LIMIT {BATCH_LIMIT})",  # nosec B608 - table is one of the fixed TENANT_TABLES/GLOBAL_TABLES constants; limit is an int constant
            (cutoff,),
        ).rowcount
    )


def sweep_expired_credentials(*, dry_run: bool = True, margin_days: int = MARGIN_DAYS) -> dict[str, Any]:
    margin_days = max(1, int(margin_days))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=margin_days)).isoformat().replace("+00:00", "Z")
    report: dict[str, Any] = {"dry_run": dry_run, "margin_days": margin_days, "cutoff": cutoff, "deleted": {}}
    totals = {t: 0 for t in (*TENANT_TABLES, *GLOBAL_TABLES)}
    with db_session() as conn:
        tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants").fetchall()]
        for table in GLOBAL_TABLES:
            totals[table] += _sweep_table(conn, table, cutoff, dry_run)
    for tid in tenant_ids:
        with db_session(tenant_id=tid) as conn:
            for table in TENANT_TABLES:
                totals[table] += _sweep_table(conn, table, cutoff, dry_run)
    report["deleted"] = totals
    report["total"] = sum(totals.values())
    return report
