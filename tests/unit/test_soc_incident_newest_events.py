from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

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
from worker.soc_agent import correlate_incident  # noqa: E402


class TestIncidentUsesNewestEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_more_than_50_events_keeps_newest_and_their_severity(self):
        asset = str(uuid4())
        with db_session() as conn:
            tid = str(conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])
            uid = str(conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"])
            conn.execute(
                "INSERT INTO authorized_assets (id, tenant_id, asset_type, identifier, display_name, owner_id, authorization_proof, scope_notes, status, authorized_until, created_at, updated_at)"
                " VALUES (?, ?, 'domain', ?, 'a', ?, 'signed', 'n', 'active', '2999-01-01T00:00:00Z', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                (asset, tid, asset, uid),
            )
            ids = [str(uuid4()) for _ in range(60)]
            for i in range(60):
                sev = "critical" if i == 59 else "low"
                conn.execute(
                    "INSERT INTO security_events (id, tenant_id, asset_id, source, event_type, severity, mitre_tactic, mitre_technique, raw_summary, normalized_json, occurred_at, created_at)"
                    " VALUES (?, ?, ?, 's', 'e', ?, 't', 't', ?, '{}', ?, '2026-01-01T00:00:00Z')",
                    (ids[i], tid, asset, sev, f"event {i}", f"2026-06-01T00:{i:02d}:00Z"),
                )
            out = correlate_incident(conn, tenant_id=tid, asset_id=asset, title="t")
        self.assertEqual(len(out["evidence_event_ids"]), 50)
        self.assertEqual(out["severity"], "critical")  # newest event was critical
        self.assertEqual(out["evidence_event_ids"][0], ids[10])  # oldest-first display of the newest 50
        self.assertEqual(out["evidence_event_ids"][-1], ids[59])


if __name__ == "__main__":
    unittest.main()
