from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.run_timeline import build_run_timeline  # noqa: E402


class _Cur:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def execute(self, sql, params=()):
        d = lambda h, m: datetime(2026, 6, 1, h, m, tzinfo=timezone.utc)
        if sql.startswith("SELECT * FROM tasks"):
            return _Cur([{"created_at": d(9, 0), "title": "t", "started_at": d(9, 1), "attempt_count": 1, "completed_at": d(9, 5),
                          "status": "completed", "error_detail": None, "cost_usd": 0.5}])
        if "FROM audit_events" in sql:
            return _Cur([{"action": "tool.executed", "outcome": "success", "occurred_at": d(9, 2), "metadata": "{}"}])
        return _Cur([{"action_type": "x", "status": "approved", "created_at": d(9, 3), "decided_at": d(9, 4)}])


class TestRunTimelinePgSafe(unittest.TestCase):
    def test_datetime_rows_are_json_safe_and_ordered(self):
        out = build_run_timeline(_Conn(), tenant_id="t", task_id="x")
        json.dumps(out)
        ats = [e["at"] for e in out["events"]]
        self.assertEqual(ats, sorted(ats))
        self.assertTrue(all(isinstance(a, str) for a in ats))
        self.assertEqual(out["events"][-1]["label"], "completed")


if __name__ == "__main__":
    unittest.main()
