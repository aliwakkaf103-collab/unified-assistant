from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in ("apps/api", "packages/providers"):
    sys.path.insert(0, str(ROOT / p))

from app.services import knowledge as k  # noqa: E402


class _Res:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


class _Conn:
    def __init__(self, dialect, count, fail_on=None):
        self.dialect, self.count, self.fail_on, self.log = dialect, count, fail_on, []

    def execute(self, sql, params=None):
        self.log.append(sql)
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("no vector")
        if sql.startswith("SELECT COUNT"):
            return _Res([{"n": self.count}])
        return _Res([{"id": "a"}, {"id": "a"}] if "<=>" in sql or "LIKE" in sql else [{"id": "full"}])


def _call(conn, q_vec):
    return k._fetch_rows(conn, "SELECT id FROM t WHERE x = ?", ["1"], q_vec=q_vec, q_terms=["a_b"], vec_col="e", text_exprs=["c"], order_col="o")


class TestFetchRows(unittest.TestCase):
    def test_sqlite_and_short_vectors_use_full_scan(self) -> None:
        self.assertEqual(_call(_Conn("sqlite", 10**6), [0.0] * 1536), [{"id": "full"}])
        c = _Conn("postgresql", 10**6)
        self.assertEqual(_call(c, [0.0] * 64), [{"id": "full"}])
        self.assertFalse(any("<=>" in s for s in c.log))

    def test_small_tenant_uses_full_scan(self) -> None:
        c = _Conn("postgresql", 10)
        self.assertEqual(_call(c, [0.0] * 1536), [{"id": "full"}])
        self.assertFalse(any("<=>" in s for s in c.log))

    def test_large_tenant_uses_candidates_deduped_and_escapes_like(self) -> None:
        c = _Conn("postgresql", k.FULL_SCAN_MAX_ROWS + 1)
        rows = _call(c, [0.0] * 1536)
        self.assertEqual(rows, [{"id": "a"}])
        self.assertTrue(any("<=>" in s for s in c.log))
        self.assertIn("RELEASE SAVEPOINT knowledge_ann", c.log)

    def test_vector_failure_rolls_back_to_savepoint_and_falls_back(self) -> None:
        c = _Conn("postgresql", k.FULL_SCAN_MAX_ROWS + 1, fail_on="<=>")
        self.assertEqual(_call(c, [0.0] * 1536), [{"id": "full"}])
        self.assertIn("ROLLBACK TO SAVEPOINT knowledge_ann", c.log)


if __name__ == "__main__":
    unittest.main()
