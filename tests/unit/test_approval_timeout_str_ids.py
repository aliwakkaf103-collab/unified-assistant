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

from datetime import datetime, timedelta, timezone  # noqa: E402

from worker.approval_timeout import expire_pending_approvals  # noqa: E402


class _Cur:
    def __init__(self, rows=None, one=None, rowcount=1):
        self._rows, self._one, self.rowcount = rows or [], one, rowcount

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._one


class _Conn:
    """Postgres-like rows: UUID ids and tz-aware datetimes."""

    def __init__(self, aid, tid):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        self.rows = [{"id": aid, "task_id": tid, "expires_at": past}]

    def execute(self, sql, params=()):
        if sql.lstrip().startswith("SELECT id, task_id"):
            return _Cur(rows=self.rows)
        if sql.lstrip().startswith("SELECT status FROM tasks"):
            return _Cur(one={"status": "awaiting_approval"})
        return _Cur()


class TestApprovalTimeoutIds(unittest.TestCase):
    def test_ids_are_plain_strings_for_postgres_rows(self):
        aid, tid = uuid4(), uuid4()
        out = expire_pending_approvals(_Conn(aid, tid), tenant_id="t")
        self.assertEqual(out, {"expired_approvals": [str(aid)], "expired_tasks": [str(tid)]})
        self.assertTrue(all(isinstance(x, str) for x in out["expired_approvals"] + out["expired_tasks"]))


if __name__ == "__main__":
    unittest.main()
