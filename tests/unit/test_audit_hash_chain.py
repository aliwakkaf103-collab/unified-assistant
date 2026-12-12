"""Tamper-evident audit hash chain: chaining, verification and break detection."""
from __future__ import annotations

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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.audit_chain import verify_chain  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.helpers import record_audit_event  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-Ledger-Passphrase-2026!"


def _event(conn, tenant_id: str, n: int, **meta) -> str:
    return record_audit_event(
        conn, tenant_id=tenant_id, actor_type="user", actor_id=None, action=f"test.chain.{n}",
        resource_type="test", resource_id=None, outcome="success", metadata={"n": n, "ключ": "قيمة", **meta},
    )


class TestAuditHashChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        reg = cls.client.post("/api/v1/auth/register", json={"email": "chain@example.test", "password": _PW, "display_name": "c", "tenant_name": "Chain WS", "tenant_slug": "chain-ws"})
        assert reg.status_code == 201, reg.text
        cls.token = cls.client.post("/api/v1/auth/session", json={"email": "chain@example.test", "password": _PW}).json()["data"]["access_token"]
        with db_session(_DB_URL) as conn:
            cls.tenant = conn.execute("SELECT id FROM tenants WHERE slug = ?", ("chain-ws",)).fetchone()["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _verify(self):
        with db_session(_DB_URL) as conn:
            return verify_chain(conn, self.tenant)

    def test_01_events_chain_and_verify(self) -> None:
        with db_session(_DB_URL) as conn:
            for i in range(5):
                _event(conn, self.tenant, i)
        res = self._verify()
        self.assertTrue(res["ok"], res)
        self.assertGreaterEqual(res["checked"], 5)
        self.assertEqual(res["head_seq"], res["checked"])
        with db_session(_DB_URL) as conn:
            rows = conn.execute("SELECT chain_seq, prev_hash, entry_hash FROM audit_events WHERE tenant_id = ? AND chain_seq IS NOT NULL ORDER BY chain_seq", (self.tenant,)).fetchall()
        self.assertEqual([r["chain_seq"] for r in rows], list(range(1, len(rows) + 1)))
        self.assertEqual(rows[0]["prev_hash"], "")
        for a, b in zip(rows, rows[1:]):
            self.assertEqual(b["prev_hash"], a["entry_hash"])

    def test_02_endpoint_returns_result(self) -> None:
        res = self.client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["data"]["ok"])
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/audit/verify").status_code, 401)

    def _tamper(self, sql: str, params=()):
        with db_session(_DB_URL) as conn:
            conn.execute("DROP TRIGGER IF EXISTS trg_audit_no_update")
            conn.execute("DROP TRIGGER IF EXISTS trg_audit_no_delete")
            conn.execute(sql, params)

    def test_03_edit_delete_and_truncate_are_detected(self) -> None:
        with db_session(_DB_URL) as conn:
            for i in range(6):
                _event(conn, self.tenant, 100 + i)
        base = self._verify()
        self.assertTrue(base["ok"])
        n = base["checked"]
        # Edit a middle row's outcome.
        self._tamper("UPDATE audit_events SET outcome = 'denied' WHERE tenant_id = ? AND chain_seq = ?", (self.tenant, n - 3))
        res = self._verify()
        self.assertFalse(res["ok"])
        self.assertEqual(res["first_break"], {"seq": n - 3, "reason": "entry_modified"})
        self._tamper("UPDATE audit_events SET outcome = 'success' WHERE tenant_id = ? AND chain_seq = ?", (self.tenant, n - 3))
        self.assertTrue(self._verify()["ok"])
        # Edit metadata.
        self._tamper("UPDATE audit_events SET metadata = '{\"n\":1}' WHERE tenant_id = ? AND chain_seq = ?", (self.tenant, n - 2))
        self.assertEqual(self._verify()["first_break"]["reason"], "entry_modified")
        # Delete a middle row: sequence gap.
        self._tamper("DELETE FROM audit_events WHERE tenant_id = ? AND chain_seq = ?", (self.tenant, n - 4))
        res = self._verify()
        self.assertFalse(res["ok"])
        self.assertEqual(res["first_break"]["reason"], "missing_or_reordered_entry")

    def test_04_tail_truncation_is_detected(self) -> None:
        other = "chain-tail-ws"
        reg = self.client.post("/api/v1/auth/register", json={"email": "tail@example.test", "password": _PW, "display_name": "t", "tenant_name": "Tail WS", "tenant_slug": other})
        self.assertIn(reg.status_code, (200, 201), reg.text)
        with db_session(_DB_URL) as conn:
            tid = conn.execute("SELECT id FROM tenants WHERE slug = ?", (other,)).fetchone()["id"]
            for i in range(4):
                _event(conn, tid, i)
            self.assertTrue(verify_chain(conn, tid)["ok"])
            top = conn.execute("SELECT MAX(chain_seq) AS m FROM audit_events WHERE tenant_id = ?", (tid,)).fetchone()["m"]
        self._tamper("DELETE FROM audit_events WHERE tenant_id = ? AND chain_seq = ?", (tid, top))
        with db_session(_DB_URL) as conn:
            res = verify_chain(conn, tid)
        self.assertFalse(res["ok"])
        self.assertEqual(res["first_break"]["reason"], "tail_missing_or_head_mismatch")

    def test_05_rolled_back_event_does_not_advance_the_chain(self) -> None:
        before = self._verify()
        try:
            with db_session(_DB_URL) as conn:
                _event(conn, self.tenant, 900)
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        after = self._verify()
        self.assertEqual(before["head_seq"], after["head_seq"])
        self.assertEqual(before["checked"], after["checked"])


if __name__ == "__main__":
    unittest.main()
