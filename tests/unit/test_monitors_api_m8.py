"""M8 user-defined site monitors: API guard, cap, tenant isolation, due-check run."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

_F = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_F.close()
_URL = f"sqlite:///{_F.name}"

from app.db import db_session, init_db  # noqa: E402
from app.deps import ApiError  # noqa: E402
from app.monitors_api import MonitorCreate, validate_target  # noqa: E402
from app.services.monitors import run_tenant_monitors  # noqa: E402
from pydantic import ValidationError  # noqa: E402


class TestMonitorsM8(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _URL
        init_db(_URL)
        with db_session(_URL) as c:
            for t in ("ta", "tb"):
                c.execute("INSERT INTO tenants (id, slug, name, created_at, updated_at) VALUES (?, ?, ?, 'x', 'x')", (t, t, t))
            c.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES ('u1', 'u1@example.test', 'u', 'x', 'x', 'x')")
            c.execute("INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES ('m1', 'ta', 'u1', 'owner', 'active', 'x')") if False else None

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        os.path.exists(_F.name) and os.remove(_F.name)

    def test_private_and_credentialed_targets_refused(self) -> None:
        for bad in ("http://127.0.0.1/", "http://169.254.169.254/x", "http://10.1.2.3/", "http://localhost/", "ftp://example.com/x"):
            with self.assertRaises(ApiError, msg=bad):
                validate_target(bad)
        with self.assertRaises(ApiError):
            validate_target("https://user:pw@example.com/health")

    def test_interval_floor(self) -> None:
        with self.assertRaises(ValidationError):
            MonitorCreate(target="https://example.org/health", interval_minutes=5)
        self.assertEqual(MonitorCreate(target="https://example.org/health").interval_minutes, 15)

    def test_due_check_runs_once_per_interval_and_records_status(self) -> None:
        now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        with db_session(_URL) as c:
            c.execute("INSERT INTO monitors (id, tenant_id, kind, target, interval_minutes, enabled, created_by, created_at) VALUES ('mon1', 'ta', 'site', 'https://example.org/h', 15, 1, 'u1', 'x')")
            c.execute("INSERT INTO monitors (id, tenant_id, kind, target, interval_minutes, enabled, created_by, created_at) VALUES ('mon2', 'tb', 'site', 'https://other.example/h', 15, 1, 'u1', 'x')")
            calls: list[str] = []

            def fake(u: str) -> int:
                calls.append(u)
                return 200

            self.assertEqual(run_tenant_monitors(c, "ta", fetch=fake, now=now)["checked"], 1)
            self.assertEqual(run_tenant_monitors(c, "ta", fetch=fake, now=now + timedelta(minutes=5))["checked"], 0)  # not due
            self.assertEqual(run_tenant_monitors(c, "ta", fetch=fake, now=now + timedelta(minutes=16))["checked"], 1)
            self.assertEqual(calls, ["https://example.org/h"] * 2)  # tenant tb's monitor never touched by ta
            row = c.execute("SELECT last_status FROM monitors WHERE id = 'mon1'").fetchone()
            self.assertEqual(row["last_status"], 200)
            self.assertIsNone(c.execute("SELECT last_status FROM monitors WHERE id = 'mon2'").fetchone()["last_status"])

    def test_down_site_counts_as_down(self) -> None:
        now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        with db_session(_URL) as c:
            c.execute("INSERT INTO monitors (id, tenant_id, kind, target, interval_minutes, enabled, created_by, created_at) VALUES ('mon3', 'tb', 'site', 'https://down.example/h', 15, 1, 'u1', 'x')")
            out = run_tenant_monitors(c, "tb", fetch=lambda u: 0 if "down" in u else 200, now=now)
        self.assertEqual(out["down"], 1)


if __name__ == "__main__":
    unittest.main()


class TestFetchStatusFallback(unittest.TestCase):
    def test_ipv4_first_then_fall_through(self) -> None:
        from app.services.safe_fetch import fetch_status

        tried: list[str] = []

        def opener(ip, host, port, scheme, path, headers, timeout):
            tried.append(ip)
            if ":" in ip:
                raise OSError("no ipv6 route")
            return 204, {}, iter([])

        st = fetch_status("http://example.test/h", resolver=lambda h, p: ["2606:2800:220:1:248:1893:25c8:1946", "93.184.216.34"], opener=opener)
        self.assertEqual((st, tried), (204, ["93.184.216.34"]))
