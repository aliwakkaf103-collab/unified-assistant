from __future__ import annotations

import importlib.util
import re
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    if str(ROOT / pkg) not in sys.path:
        sys.path.insert(0, str(ROOT / pkg))

from app.db import SQLITE_DDL  # noqa: E402


def _load():
    spec = importlib.util.spec_from_file_location("m0021", ROOT / "migrations/versions/0021_pg_index_gaps.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestIndexGaps(unittest.TestCase):
    def test_revision_chain(self):
        m = _load()
        self.assertEqual(m.down_revision, "0020_scrub_error_detail_secrets")
        self.assertTrue((ROOT / "migrations/versions/0020_scrub_error_detail_secrets.py").exists())

    def test_single_alembic_head(self):
        revs, downs = set(), set()
        for f in (ROOT / "migrations/versions").glob("*.py"):
            t = f.read_text()
            revs.add(re.search(r'^revision = "([^"]+)"', t, re.M).group(1))
            d = re.search(r'^down_revision = (?:"([^"]+)"|None)', t, re.M)
            if d and d.group(1):
                downs.add(d.group(1))
        self.assertEqual(len(revs - downs), 1, revs - downs)

    def test_columns_exist_and_names_unique(self):
        m = _load()
        conn = sqlite3.connect(":memory:")
        conn.executescript(SQLITE_DDL)
        names = [n for n, _, _ in m.INDEXES]
        self.assertEqual(len(names), len(set(names)))
        for name, table, cols in m.INDEXES:
            have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            self.assertTrue(have, f"{table} missing")
            for c in re.findall(r"\b([a-z_]+)\b(?: DESC)?", cols.strip("()")):
                if c != "desc":
                    self.assertIn(c, have, f"{name}: {table}.{c}")

    def test_sql_is_idempotent_and_valid_in_sqlite(self):
        m = _load()
        conn = sqlite3.connect(":memory:")
        conn.executescript(SQLITE_DDL)
        for _ in range(2):
            for name, table, cols in m.INDEXES:
                conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {cols}")


if __name__ == "__main__":
    unittest.main()
