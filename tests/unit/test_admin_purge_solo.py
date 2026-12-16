"""purge_user must purge each solo tenant exactly once.

Found 2026-12-03: purge_user built the solo-tenant list in its membership
scan, then re-ran an identical count loop over the same memberships and
appended every solo tenant a second time. Each solo tenant was therefore
purged twice: doubled delete passes over every tenant table and a repeated
DELETE on the tenants row. The duplicated block is removed; the first scan
is the single source of the solo list.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services import admin_purge  # noqa: E402


def _conn_with_two_solo_tenants():
    conn = MagicMock()
    conn.execute.return_value.fetchall.side_effect = [
        [{"id": "t1"}, {"id": "t2"}],  # SELECT id FROM tenants
    ]
    fetchone_results = iter([
        {"x": 1}, {"n": 1},  # t1: member, count 1 -> solo
        {"x": 1}, {"n": 1},  # t2: member, count 1 -> solo
    ])
    conn.execute.return_value.fetchone.side_effect = lambda: next(fetchone_results)
    return conn


class TestPurgeUserSolo(unittest.TestCase):
    def test_each_solo_tenant_purged_once(self):
        conn = _conn_with_two_solo_tenants()
        with patch.object(admin_purge, "purge_tenant") as pt, \
             patch.object(admin_purge, "_tables_with_column", return_value=[]):
            admin_purge.purge_user(conn, "u1", "u@example.com")
        purged = sorted(str(c.args[1]) for c in pt.call_args_list)
        self.assertEqual(purged, ["t1", "t2"], f"solo tenants purged with duplicates: {purged}")

    def test_shared_tenant_not_purged(self):
        conn = MagicMock()
        conn.execute.return_value.fetchall.side_effect = [[{"id": "t1"}, {"id": "t2"}]]
        fetchone_results = iter([
            {"x": 1}, {"n": 1},   # t1: solo
            {"x": 1}, {"n": 3},   # t2: shared with others
        ])
        conn.execute.return_value.fetchone.side_effect = lambda: next(fetchone_results)
        with patch.object(admin_purge, "purge_tenant") as pt, \
             patch.object(admin_purge, "detach_user_references") as det, \
             patch.object(admin_purge, "_tables_with_column", return_value=[]):
            admin_purge.purge_user(conn, "u1", "u@example.com")
        purged = [str(c.args[1]) for c in pt.call_args_list]
        self.assertEqual(purged, ["t1"])
        self.assertEqual(det.call_count, 1, "only the shared tenant needs references detached")


if __name__ == "__main__":
    unittest.main()
