"""Pooled close() must roll back the transaction that commit() reopens (INTRANS log spam)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import DBConnection  # noqa: E402


class _Raw:
    def __init__(self):
        self.calls = []

    def rollback(self):
        self.calls.append("rollback")


class _Pool:
    def __init__(self, raw):
        self.raw = raw

    def putconn(self, conn):
        self.raw.calls.append("putconn")


class CloseRollbackTest(unittest.TestCase):
    def test_pooled_close_rolls_back_before_returning(self):
        raw = _Raw()
        c = DBConnection(raw, "postgresql")
        c._pool = _Pool(raw)
        c.close()
        self.assertEqual(raw.calls, ["rollback", "putconn"])
        c.close()  # idempotent
        self.assertEqual(raw.calls, ["rollback", "putconn"])


if __name__ == "__main__":
    unittest.main()
