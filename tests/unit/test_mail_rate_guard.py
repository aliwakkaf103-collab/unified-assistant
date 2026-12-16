"""G04: mail-layer send rate guard over the mail_deliveries log."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_after, utc_now  # noqa: E402
from app.services import transactional_mail as tm  # noqa: E402


def _create_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mail_deliveries (
            id TEXT PRIMARY KEY,
            recipient TEXT NOT NULL,
            kind TEXT NOT NULL,
            channel TEXT NOT NULL,
            status TEXT NOT NULL,
            error TEXT,
            created_at TEXT NOT NULL
        )
        """
    )


def _log_send(conn, recipient: str, kind: str, *, when: str | None = None) -> None:
    conn.execute(
        "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?, ?, ?, 'log', 'sent', NULL, ?)",
        (str(uuid4()), recipient, kind, when or utc_now()),
    )


class TestMailRateGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            _create_table(conn)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        with db_session() as conn:
            conn.execute("DELETE FROM mail_deliveries")

    def test_allows_under_limits(self) -> None:
        with db_session() as conn:
            _log_send(conn, "a@x.com", "login_code")
            tm.check_mail_rate_guard(conn, recipient="a@x.com", kind="login_code")

    def test_blocks_per_recipient_across_kinds(self) -> None:
        with db_session() as conn:
            for _ in range(10):
                _log_send(conn, "b@x.com", "welcome")
            with self.assertRaises(tm.MailRateLimitedError):
                tm.check_mail_rate_guard(conn, recipient="b@x.com", kind="login_code")

    def test_blocks_per_kind_before_per_recipient(self) -> None:
        with db_session() as conn:
            for _ in range(5):
                _log_send(conn, "c@x.com", "login_code")
            # different kind still allowed at 5 total
            tm.check_mail_rate_guard(conn, recipient="c@x.com", kind="welcome")
            with self.assertRaises(tm.MailRateLimitedError):
                tm.check_mail_rate_guard(conn, recipient="c@x.com", kind="login_code")

    def test_old_sends_outside_window_do_not_count(self) -> None:
        with db_session() as conn:
            for _ in range(10):
                _log_send(conn, "d@x.com", "login_code", when=utc_after(hours=-2))
            tm.check_mail_rate_guard(conn, recipient="d@x.com", kind="login_code")

    def test_failed_sends_do_not_count(self) -> None:
        with db_session() as conn:
            for _ in range(10):
                conn.execute(
                    "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?, ?, 'login_code', 'none', 'failed', 'x', ?)",
                    (str(uuid4()), "e@x.com", utc_now()),
                )
            tm.check_mail_rate_guard(conn, recipient="e@x.com", kind="login_code")

    def test_env_can_disable(self) -> None:
        with db_session() as conn:
            for _ in range(10):
                _log_send(conn, "f@x.com", "login_code")
            with patch.dict(os.environ, {"A30_MAIL_RATE_PER_RECIPIENT_HOUR": "0", "A30_MAIL_RATE_PER_KIND_HOUR": "0"}):
                tm.check_mail_rate_guard(conn, recipient="f@x.com", kind="login_code")

    def test_send_with_channels_enforces_guard(self) -> None:
        with db_session() as conn:
            for _ in range(5):
                _log_send(conn, "g@x.com", "welcome")
            with self.assertRaises(tm.MailRateLimitedError):
                tm._send_with_channels(
                    conn,
                    recipient="g@x.com",
                    kind="welcome",
                    build_message=lambda s: None,
                    strict=False,
                    log_context="x",
                )

    def test_lookup_failure_allows_send(self) -> None:
        class BrokenConn:
            def execute(self, *a, **k):
                raise RuntimeError("no table")

        tm.check_mail_rate_guard(BrokenConn(), recipient="h@x.com", kind="login_code")


if __name__ == "__main__":
    unittest.main()
