from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from app.db import db_session, init_db  # noqa: E402
from app.helpers import get_idempotency_record, save_idempotency_record  # noqa: E402


class TestIdempotencyExpiry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            cls.tid = str(conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def _save(self, conn, key, body):
        save_idempotency_record(conn, tenant_id=self.tid, idempotency_key=key, method="POST", path="/x", request_hash="h", response_status=201, response_body=body)

    def test_live_record_replays(self):
        with db_session() as conn:
            self._save(conn, "k-live", {"a": 1})
            self.assertIsNotNone(get_idempotency_record(conn, tenant_id=self.tid, idempotency_key="k-live"))

    def test_expired_record_is_ignored_and_key_reusable(self):
        with db_session() as conn:
            self._save(conn, "k-old", {"a": 1})
            conn.execute("UPDATE idempotency_records SET expires_at = '2020-01-01T00:00:00Z' WHERE idempotency_key = 'k-old'")
            self.assertIsNone(get_idempotency_record(conn, tenant_id=self.tid, idempotency_key="k-old"))
            self._save(conn, "k-old", {"a": 2})  # would hit UNIQUE(tenant_id, idempotency_key) if the stale row stayed
            row = get_idempotency_record(conn, tenant_id=self.tid, idempotency_key="k-old")
            body = row["response_body"]
            if isinstance(body, str):  # jsonb comes back as dict on PG, text on SQLite
                body = json.loads(body)
            self.assertEqual(body, {"a": 2})


if __name__ == "__main__":
    unittest.main()
