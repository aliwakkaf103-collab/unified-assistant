#!/usr/bin/env python3
"""Dry run for the M8 monitors (services/monitors.py). No secrets, nothing sent anywhere but 127.0.0.1.

Two modes:

  scenario (default)  End-to-end proof on a SCRATCH database: registers a throwaway tenant, seeds one stuck task and one
                      fresh task, starts a local HTTP server (200, 500, and a closed port) and runs check_stuck_tasks and
                      check_sites with the REAL urllib fetch. Asserts the notifications. It writes to the database, so it
                      refuses anything that is not sqlite or a Postgres you explicitly pass with --scratch-postgres.
                      python scripts/monitors_dry_run.py                      # temp sqlite, safe anywhere
                      DATABASE_URL=postgresql://... python scripts/monitors_dry_run.py --scratch-postgres

  probe               READ-ONLY against whatever DATABASE_URL points to (including prod). Only SELECTs: counts tasks that
                      the stuck-task monitor would flag per tenant, and fetches each URL in A30_MONITOR_URLS once (GET).
                      It inserts nothing and creates no notifications.
                      DATABASE_URL=... A30_MONITOR_URLS=https://host/health python scripts/monitors_dry_run.py --probe
Exit 0 = all checks passed, 1 = a check failed.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers",
            "packages/persona", "packages/helpers", "packages/jobs"):
    sys.path.insert(0, str(ROOT / pkg))

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


class _H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        code = 500 if self.path.startswith("/boom") else 200
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b"x")

    def log_message(self, *a):  # silence
        pass


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def probe() -> int:
    from app.db import db_session
    from app.services import monitors

    cutoff = datetime.now(timezone.utc) - timedelta(hours=monitors.STUCK_HOURS)
    marks = ",".join("?" for _ in monitors.STUCK_STATUSES)
    with db_session() as conn:
        tenants = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()]
    total = 0
    for tid in tenants:
        with db_session(tenant_id=tid) as conn:
            rows = conn.execute(f"SELECT updated_at FROM tasks WHERE tenant_id = ? AND status IN ({marks})", (tid, *monitors.STUCK_STATUSES)).fetchall()
        n = sum(1 for r in rows if (d := monitors._dt(r["updated_at"])) is not None and d < cutoff)
        total += n
        if n:
            print(f"tenant {tid[:8]}: {n} task(s) stuck over {monitors.STUCK_HOURS:g}h")
    print(f"stuck tasks across {len(tenants)} tenant(s): {total} (nothing written)")
    urls = [u.strip() for u in os.getenv("A30_MONITOR_URLS", "").split(",") if u.strip()]
    for u in urls:
        status = monitors.default_fetch(u)
        print(f"{u} -> {status or 'unreachable'}  ({'would alert' if not (0 < status < 500) else 'ok'})")
    if not urls:
        print("A30_MONITOR_URLS not set: no site checked")
    return 0


def scenario(scratch_postgres: bool) -> int:
    url = os.getenv("DATABASE_URL", "")
    if url and not url.startswith("sqlite") and not scratch_postgres:
        print("Refusing: DATABASE_URL is not sqlite. Pass --scratch-postgres only for a throwaway database.", file=sys.stderr)
        return 2
    tmp = None
    if not url:
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        tmp = f.name
        os.environ["DATABASE_URL"] = f"sqlite:///{tmp}"
    try:
        from fastapi.testclient import TestClient
        from app.db import db_session, init_db, utc_now
        from app.main import app
        from app.services import monitors

        init_db()
        c = TestClient(app, raise_server_exceptions=False)
        slug = "dry" + secrets.token_hex(4)
        pw = "Aa1!" + secrets.token_urlsafe(18)
        email = f"{slug}@example.test"
        r = c.post("/api/v1/auth/register", json={"email": email, "password": pw, "display_name": slug, "tenant_name": slug, "tenant_slug": slug})
        check("register throwaway tenant", r.status_code == 201, str(r.status_code))
        sess = c.post("/api/v1/auth/session", json={"email": email, "password": pw}).json()["data"]
        tok = sess["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        pid = c.post("/api/v1/projects", json={"key": "dry", "name": "Dry"}, headers=h).json()["data"]["id"]
        # Row level security hides the project from a session with no tenant context, so take the ids from the login reply.
        tid, uid = str(sess["tenant_id"]), str(sess["user_id"])
        now = datetime.now(timezone.utc)

        def add(status: str, age_h: float) -> None:
            ts = (now - timedelta(hours=age_h)).isoformat()
            with db_session(tenant_id=tid) as conn:
                conn.execute(
                    "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, operation_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (str(uuid4()), tid, pid, uid, "dry", status, str(uuid4()), ts, ts),
                )

        add("running", 48)   # stuck
        add("running", 1)    # fresh
        add("completed", 99)  # old but done
        with db_session(tenant_id=tid) as conn:
            s1 = monitors.check_stuck_tasks(conn, tid, now=now)
            s2 = monitors.check_stuck_tasks(conn, tid, now=now)
        check("stuck: exactly 1 stuck task", s1["stuck"] == 1, str(s1))
        check("stuck: owner notified once", s1["notified"] == 1 and s2["notified"] == 0, f"{s1['notified']},{s2['notified']}")

        os.environ["A30_MONITOR_ALLOW_PRIVATE"] = "1"  # the dry run watches its own loopback server
        srv = HTTPServer(("127.0.0.1", 0), _H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        dead = f"http://127.0.0.1:{_closed_port()}/"
        try:
            check("real fetch: 200", monitors.default_fetch(base + "/ok") == 200)
            check("real fetch: 500", monitors.default_fetch(base + "/boom") == 500)
            check("real fetch: closed port is 0", monitors.default_fetch(dead) == 0)
            with db_session(tenant_id=tid) as conn:
                up = monitors.check_sites(conn, tid, [base + "/ok"], now=now)
                down500 = monitors.check_sites(conn, tid, [base + "/boom"], now=now)
                down0 = monitors.check_sites(conn, tid, [dead], now=now)
                again = monitors.check_sites(conn, tid, [base + "/boom"], now=now)
            check("site up: no alert", up["down"] == 0 and up["notified"] == 0, str(up))
            check("site 500: owner alerted", down500["down"] == 1 and down500["notified"] == 1, str(down500))
            check("site unreachable: owner alerted", down0["down"] == 1 and down0["notified"] == 1, str(down0))
            check("same site same 6h bucket: not re-alerted", again["notified"] == 0, str(again))
        finally:
            srv.shutdown()
        with db_session(tenant_id=tid) as conn:
            rows = conn.execute("SELECT notification_type, payload FROM notifications WHERE tenant_id = ?", (tid,)).fetchall()
            tsk = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE tenant_id = ? AND status = 'running'", (tid,)).fetchone()["n"]
        kinds = sorted(str(r["notification_type"]) for r in rows)
        check("notifications written", kinds == ["monitor_site_down", "monitor_site_down", "monitor_stuck_tasks"], str(kinds))
        check("tasks untouched (2 still running)", int(tsk) == 2, str(tsk))
        check("no URL secrets in payloads", all("token" not in str(r["payload"]).lower() for r in rows))
        print(json.dumps({"tenant": tid[:8], "dialect": "postgresql" if os.environ["DATABASE_URL"].startswith("postgres") else "sqlite"}))
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probe", action="store_true", help="read-only against DATABASE_URL (prod-safe)")
    ap.add_argument("--scratch-postgres", action="store_true", help="allow scenario mode on the Postgres in DATABASE_URL (throwaway only)")
    a = ap.parse_args()
    rc = probe() if a.probe else scenario(a.scratch_postgres)
    if rc:
        return rc
    if not a.probe:
        print("RESULT:", "FAIL " + ", ".join(FAILS) if FAILS else "ALL PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
