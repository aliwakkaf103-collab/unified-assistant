from __future__ import annotations

import sys
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from datetime import datetime, timezone  # noqa: E402

from worker.heartbeat_feed import build_heartbeat_feed  # noqa: E402


class _Cur:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        return _Cur(self.rows)


class TestHeartbeatFeedIds(unittest.TestCase):
    def test_uuid_ids_and_datetime_heartbeats_become_json_safe(self):
        import json

        now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        aid = uuid4()
        rows = [{"id": aid, "state": "running", "last_heartbeat_at": datetime(2026, 6, 1, 11, 59, 50, tzinfo=timezone.utc)}]
        out = build_heartbeat_feed(_Conn(rows), tenant_id="t", now=now)
        self.assertEqual(out["agents"][0]["id"], str(aid))
        self.assertEqual(out["agents"][0]["status"], "healthy")
        json.dumps(out)  # must serialize without a custom encoder


if __name__ == "__main__":
    unittest.main()
