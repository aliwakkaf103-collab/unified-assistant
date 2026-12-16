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

from worker import stale_recovery  # noqa: E402


class _Cur:
    def __init__(self, rows=None, rowcount=1):
        self._rows, self.rowcount = rows or [], rowcount

    def fetchall(self):
        return self._rows


class _Conn:
    """Agent flips state between plan and update: UPDATE matches 0 rows."""

    def __init__(self, rows, update_rowcount):
        self.rows, self.update_rowcount = rows, update_rowcount

    def execute(self, sql, params=()):
        if sql.lstrip().upper().startswith("SELECT"):
            return _Cur(self.rows)
        return _Cur(rowcount=self.update_rowcount)


class TestApplyOnlyReportsRealMoves(unittest.TestCase):
    def test_lost_race_not_reported(self):
        from datetime import datetime, timezone

        aid = uuid4()
        rows = [{"id": aid, "state": "running", "last_heartbeat_at": "2026-06-01T11:00:00Z"}]
        now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(stale_recovery.apply_recovery(_Conn(rows, 0), tenant_id="t", now=now), [])
        moves = stale_recovery.apply_recovery(_Conn(rows, 1), tenant_id="t", now=now)
        self.assertEqual(moves, [{"id": str(aid), "from": "running", "to": "degraded"}])


if __name__ == "__main__":
    unittest.main()
