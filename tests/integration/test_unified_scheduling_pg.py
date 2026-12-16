"""Opt-in restricted-role worker proof. Use only a disposable migrated PG.

TEST_SCHEDULER_PG_ADMIN_URL seeds fixtures. TEST_SCHEDULER_PG_APP_URL must
connect directly as ai_app_user, like the actual worker, not SET ROLE.
"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
for package in ("apps/api", "apps/worker", *(f"packages/{name}" for name in (
    "contracts", "domain", "providers", "policies", "persona", "jobs", "helpers", "voice",
))):
    sys.path.insert(0, str(ROOT / package))

from app.db import db_session  # noqa: E402
from app.unified_brief import UnifiedBriefStore, deliver_due_briefs  # noqa: E402
from app.unified_reminders import UnifiedReminderStore  # noqa: E402
from worker.main import run_brief_delivery_safely, run_reminder_delivery_safely  # noqa: E402


def test_schedulers_with_actual_rls_role(monkeypatch):
    admin = os.getenv("TEST_SCHEDULER_PG_ADMIN_URL")
    runtime = os.getenv("TEST_SCHEDULER_PG_APP_URL")
    if not admin or not runtime:
        pytest.skip("requires opt-in disposable migrated PostgreSQL")
    a, b, paused = (str(uuid4()) for _ in range(3))
    users = {a: [str(uuid4()), str(uuid4())], b: [str(uuid4())], paused: [str(uuid4())]}
    with db_session(admin, pooled=False) as conn:
        assert conn.execute("SELECT count(*) AS n FROM tenants").fetchone()["n"] == 0, "use a fresh test cluster"
        for tenant, ids in users.items():
            conn.execute("INSERT INTO tenants (id, slug, name, status) VALUES (?, ?, 'Test tenant', ?)",
                         (tenant, tenant, "suspended" if tenant == paused else "active"))
            for user in ids:
                conn.execute("INSERT INTO users (id, email, display_name, password_hash) VALUES (?, ?, 'Test user', 'unused')",
                             (user, f"{user}@example.test"))
    monkeypatch.setenv("DATABASE_URL", runtime)
    try:
        for tenant, ids in users.items():
            with db_session(tenant_id=tenant) as conn:
                for user in ids:
                    UnifiedReminderStore(conn, tenant, user).add(0, f"Reminder {user}", time.time() - 5)
                    UnifiedReminderStore(conn, tenant, user).add(0, f"Upcoming {user}", time.time() + 3600)
                    UnifiedBriefStore(conn, tenant, user).set(0, "00:00")
        with db_session() as conn:
            row = conn.execute("SELECT current_user AS username, rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user").fetchone()
            assert row == {"username": "ai_app_user", "rolbypassrls": False, "rolsuper": False}
            for table in ("user_reminders", "user_briefs", "notifications"):
                assert conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] == 0  # noqa: S608 - fixed table names
        with db_session(tenant_id=a) as conn:
            for table in ("user_reminders", "user_briefs"):
                rows = conn.execute(f"SELECT user_id FROM {table}").fetchall()  # noqa: S608 - fixed table names
                assert {str(row["user_id"]) for row in rows} == set(users[a])

        # Two real worker runs compete. For briefs, synchronization at claim
        # guarantees both workers read the same pending row before updating it.
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sum(pool.map(lambda _: run_reminder_delivery_safely(), range(2))) == 3
        assert run_reminder_delivery_safely() == 0
        each_user = {u: threading.Barrier(2) for t in (a, b) for u in users[t]}
        original = UnifiedBriefStore.claim_day

        def claim_together(store, *args):
            each_user[store.user_id].wait(timeout=10)
            return original(store, *args)

        with monkeypatch.context() as race:
            race.setattr(UnifiedBriefStore, "claim_day", claim_together)
            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sum(pool.map(lambda _: run_brief_delivery_safely(), range(2))) == 3
        assert run_brief_delivery_safely() == 0

        for tenant, ids in users.items():
            with db_session(tenant_id=tenant) as conn:
                rows = conn.execute("SELECT tenant_id, user_id, notification_type, body FROM notifications").fetchall()
                assert {str(row["tenant_id"]) for row in rows} == ({tenant} if tenant != paused else set())
                expected = Counter((u, kind) for u in ids for kind in ("reminder", "brief")) if tenant != paused else Counter()
                assert Counter((str(r["user_id"]), r["notification_type"]) for r in rows) == expected
                assert all(str(r["user_id"]) in r["body"] for r in rows if r["notification_type"] == "reminder")
                for row in rows:
                    user = str(row["user_id"])
                    assert user in row["body"]
                    assert all(other not in row["body"] for others in users.values() for other in others if other != user)

        # Failed, unacknowledged sender can retry; successful occurrence can't.
        user = users[b][0]
        with db_session(tenant_id=b) as conn:
            UnifiedBriefStore(conn, b, user).set(0, "00:00")

        async def fail(*_):
            raise RuntimeError("synthetic send failure")

        assert deliver_due_briefs(fail) == 0
        sends = []

        async def ok(t, u, _):
            await asyncio.sleep(0)
            sends.append((t, u))

        assert deliver_due_briefs(ok) == 1
        assert deliver_due_briefs(ok) == 0
        assert sends == [(b, user)]
        # An ambiguous external ACK plus failed in-app fallback must not be replayed.
        from jobs.delivery import DeliveryUncertain

        from app import telegram_channel as tg

        with db_session(tenant_id=b) as conn:
            UnifiedReminderStore(conn, b, user).add(0, "Synthetic ambiguous reminder", time.time() - 5)
            UnifiedBriefStore(conn, b, user).set(0, "00:00")
            conn.execute(
                "INSERT INTO telegram_links (id, tenant_id, user_id, chat_id, created_at) VALUES (?, ?, ?, '555', now())",
                (str(uuid4()), b, user),
            )
        attempts = []

        def uncertain(*args):
            attempts.append(args[3])
            raise DeliveryUncertain("synthetic combined delivery failure")

        with monkeypatch.context() as bad_delivery:
            bad_delivery.setattr(tg, "deliver_scheduled_message", uncertain)
            for _ in range(2):
                assert run_reminder_delivery_safely() == 0
                assert run_brief_delivery_safely() == 0
        assert attempts == ["reminder", "brief"]
    finally:
        with db_session(admin, pooled=False) as conn:
            for tenant, ids in users.items():
                conn.execute("DELETE FROM telegram_links WHERE tenant_id = ?", (tenant,))
                conn.execute("DELETE FROM notifications WHERE tenant_id = ?", (tenant,))
                conn.execute("DELETE FROM tenants WHERE id = ?", (tenant,))
                for user in ids:
                    conn.execute("DELETE FROM users WHERE id = ?", (user,))
