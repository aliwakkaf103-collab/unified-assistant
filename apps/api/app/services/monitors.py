"""M8 per-source monitors. Read-only checks that raise in-app notifications through the normal notifications table.

Off unless the worker flag A30_MONITORS_ENABLED is set. Two watchers:
- stuck tasks: tasks still pending/queued/running/retrying with no update for STUCK_HOURS. One notification per
  member per UTC day while any are stuck (type 'monitor_stuck_tasks').
- site down: each URL in A30_MONITOR_URLS (comma list, http/https only, set by the operator, never by users) gets one
  GET with a short timeout. A failure or a 5xx notifies tenant OWNERS, at most once per URL per 6 hour bucket
  (type 'monitor_site_down').
The budget watcher already exists (services/budget_warnings.py). Backup: check_backup reads reports posted by scripts/neon_backup.py
(app/backup_status.py, docs/BACKUP_STATUS.md); inactive unless reporting is configured.
Nothing here changes a task or any other row except inserting notifications. Notifications created inside a user's quiet
window carry payload.quiet like every other creator.
"""
from __future__ import annotations

from app.envutil import env_float

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import uuid4

STUCK_HOURS = env_float("A30_MONITOR_STUCK_HOURS", 6)
SITE_TIMEOUT_SECONDS = 5.0
SITE_BUCKET_HOURS = 6
STUCK_STATUSES = ("pending", "queued", "running", "retrying")


def _dt(v: Any) -> datetime | None:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _iso(now: datetime) -> str:
    return now.isoformat().replace("+00:00", "Z")


def _notify(conn: Any, tenant_id: str, user_id: str, ntype: str, title: str, body: str, marker: dict[str, Any], now: datetime) -> bool:
    """Insert once per (user, type, marker). Returns True when a row was created."""
    # payload is jsonb on Postgres, so LIKE does not work there. Compare the marker in Python instead (works on both).
    rows = conn.execute(
        "SELECT payload FROM notifications WHERE tenant_id = ? AND user_id = ? AND notification_type = ? ORDER BY created_at DESC LIMIT 200",
        (tenant_id, user_id, ntype),
    ).fetchall()
    for r in rows:
        raw = r["payload"]
        try:
            have = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(have, dict) and all(have.get(k) == v for k, v in marker.items()):
            return False
    from app.notification_prefs import notification_enabled
    from app.quiet_hours import quiet_now

    if not notification_enabled(conn, tenant_id=tenant_id, user_id=user_id, notification_type=ntype):
        return False  # the user muted this type
    payload = dict(marker)

    if quiet_now(conn, tenant_id=tenant_id, user_id=user_id, now_utc=now):
        payload["quiet"] = True
    conn.execute(
        "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)",
        (uuid4().hex, tenant_id, user_id, ntype, title, body, json.dumps(payload, ensure_ascii=False), _iso(now)),
    )
    return True


def _members(conn: Any, tenant_id: str, owners_only: bool = False) -> list[str]:
    q = "SELECT user_id FROM tenant_memberships WHERE tenant_id = ? AND status = 'active'"
    if owners_only:
        q += " AND role = 'owner'"
    return [str(r["user_id"]) for r in conn.execute(q, (tenant_id,)).fetchall()]


def check_stuck_tasks(conn: Any, tenant_id: str, *, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=STUCK_HOURS)
    marks = ",".join("?" for _ in STUCK_STATUSES)
    rows = conn.execute(f"SELECT updated_at FROM tasks WHERE tenant_id = ? AND task_type != 'todo' AND status IN ({marks})", (tenant_id, *STUCK_STATUSES)).fetchall()  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
    stuck = sum(1 for r in rows if (d := _dt(r["updated_at"])) is not None and d < cutoff)
    out = {"stuck": stuck, "notified": 0}
    if not stuck:
        return out
    day = now.strftime("%Y-%m-%d")
    for uid in _members(conn, tenant_id):
        if _notify(conn, tenant_id, uid, "monitor_stuck_tasks", "Tasks look stuck",
                   f"{stuck} task(s) have not moved in over {STUCK_HOURS:g} hours.", {"day": day}, now):
            out["notified"] += 1
    return out


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401 - a 3xx is reported, never followed
        return None


def _plain_fetch(url: str) -> int:
    """Local/dry-run path (A30_MONITOR_ALLOW_PRIVATE=1): no address checks, still no redirects."""
    if not url.lower().startswith(("http://", "https://")):
        return 0
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "a30-monitor"})
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=SITE_TIMEOUT_SECONDS) as r:  # noqa: S310  # nosec B310 - scheme checked above, operator-only flag
            return int(r.status)
    except urllib.error.HTTPError as e:
        return int(e.code)
    except Exception:
        return 0


def default_fetch(url: str) -> int:
    """Return the HTTP status, or 0 when unreachable or blocked. Only public http/https hosts.

    Goes through services.safe_fetch.fetch_status: private, loopback, link-local and metadata addresses
    are refused, the connection is pinned to the checked IP (no DNS rebinding) and redirects are not followed.
    Operators who really need to watch a private host (and the local dry run) set A30_MONITOR_ALLOW_PRIVATE=1,
    which skips the address check but still never follows redirects.
    """
    if os.getenv("A30_MONITOR_ALLOW_PRIVATE") == "1":
        return _plain_fetch(url)
    from app.services.safe_fetch import fetch_status

    try:
        return fetch_status(url, timeout=SITE_TIMEOUT_SECONDS)
    except Exception:  # UnsafeUrlError (blocked or unreachable) and anything unexpected report as down
        return 0


BACKUP_MAX_AGE_DAYS = env_float("A30_BACKUP_MAX_AGE_DAYS", 8)


def check_backup(conn: Any, tenant_id: str, *, now: datetime | None = None) -> dict[str, int]:
    """Alert the report tenant's owners when the backup report is missing, older than BACKUP_MAX_AGE_DAYS, or failed.
    Does nothing unless backup reporting is configured (see app/backup_status.py) and this is the report tenant."""
    from app.backup_status import latest_report, report_config

    out = {"problem": 0, "notified": 0}
    cfg = report_config()
    if cfg is None or cfg[1] != tenant_id:
        return out
    now = now or datetime.now(timezone.utc)
    rep = latest_report(conn, tenant_id)
    if rep is None:
        why = "no backup has been reported yet"
    elif not rep["ok"]:
        why = "the last backup reported a failure"
    elif now - rep["at"] > timedelta(days=BACKUP_MAX_AGE_DAYS):
        why = f"the last good backup report is older than {BACKUP_MAX_AGE_DAYS:g} days"
    else:
        return out
    out["problem"] = 1
    day = now.strftime("%Y-%m-%d")
    for uid in _members(conn, tenant_id, owners_only=True):
        if _notify(conn, tenant_id, uid, "monitor_backup", "Backup check", f"Backup problem: {why}.", {"backup_day": day}, now):
            out["notified"] += 1
    return out


def check_sites(conn: Any, tenant_id: str, urls: list[str], *, fetch: Callable[[str], int] = default_fetch, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    bucket = f"{now.strftime('%Y-%m-%d')}T{now.hour // SITE_BUCKET_HOURS:02d}"
    out = {"checked": 0, "down": 0, "notified": 0}
    for url in urls:
        out["checked"] += 1
        status = fetch(url)
        if 0 < status < 500:
            continue
        out["down"] += 1
        for uid in _members(conn, tenant_id, owners_only=True):
            if _notify(conn, tenant_id, uid, "monitor_site_down", "Site check failed",
                       f"{url} did not answer normally (status {status or 'unreachable'}).", {"url": url, "bucket": bucket}, now):
                out["notified"] += 1
    return out


def run_tenant_monitors(conn: Any, tenant_id: str, *, fetch: Callable[[str], int] = default_fetch, now: datetime | None = None) -> dict[str, int]:
    """Check the tenant's own authorized site monitors that are due, record the result, notify owners when down."""
    now = now or datetime.now(timezone.utc)
    out = {"checked": 0, "down": 0, "notified": 0}
    rows = conn.execute("SELECT id, target, interval_minutes, last_run_at FROM monitors WHERE tenant_id = ? AND enabled = ? AND kind = 'site'", (tenant_id, True)).fetchall()
    for r in rows:
        last = _dt(r["last_run_at"]) if r["last_run_at"] else None
        if last is not None and now - last < timedelta(minutes=int(r["interval_minutes"])):
            continue
        status = fetch(str(r["target"]))
        conn.execute("UPDATE monitors SET last_run_at = ?, last_status = ? WHERE id = ? AND tenant_id = ?", (_iso(now), status, str(r["id"]), tenant_id))
        res = check_sites(conn, tenant_id, [str(r["target"])], fetch=lambda _u, s=status: s, now=now)
        out["checked"] += 1
        out["down"] += res["down"]
        out["notified"] += res["notified"]
    return out


def run_monitors(*, urls: list[str] | None = None, fetch: Callable[[str], int] = default_fetch, now: datetime | None = None) -> dict[str, int]:
    """One pass over active tenants. Site checks fetch each URL once per pass, then notify per tenant."""
    from app.db import db_session

    if urls is None:
        urls = [u.strip() for u in os.getenv("A30_MONITOR_URLS", "").split(",") if u.strip()]
    results = {u: fetch(u) for u in urls}
    stats = {"tenants": 0, "stuck_notified": 0, "site_down": sum(1 for s in results.values() if not (0 < s < 500)), "site_notified": 0, "backup_notified": 0}
    with db_session() as conn:
        tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()]
    for tid in tenant_ids:
        with db_session(tenant_id=tid) as conn:
            stats["stuck_notified"] += check_stuck_tasks(conn, tid, now=now)["notified"]
            stats["backup_notified"] += check_backup(conn, tid, now=now)["notified"]
            stats["site_notified"] += check_sites(conn, tid, urls, fetch=lambda u: results[u], now=now)["notified"]
            stats["site_notified"] += run_tenant_monitors(conn, tid, fetch=fetch, now=now)["notified"]
        stats["tenants"] += 1
    return stats
