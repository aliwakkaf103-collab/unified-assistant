"""The SQLite bootstrap must create mail_deliveries (mirrors alembic 0015) so the
transactional-mail rate guard actually guards in SQLite environments instead of
failing open with 'no such table'."""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.db import init_db  # noqa: E402


class TestMailDeliveriesSchema(unittest.TestCase):
    def test_init_db_creates_mail_deliveries(self) -> None:
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        import sqlite3

        raw = sqlite3.connect(TEST_DB_FILE.name)
        try:
            cols = [r[1] for r in raw.execute("PRAGMA table_info(mail_deliveries)").fetchall()]
        finally:
            raw.close()
        for col in ("id", "recipient", "kind", "channel", "status", "error", "created_at"):
            self.assertIn(col, cols, f"mail_deliveries.{col} missing from SQLite bootstrap")

    def test_ddl_comment_points_at_alembic_0015(self) -> None:
        ddl = (ROOT_DIR / "apps/api/app/db.py").read_text(encoding="utf-8")
        self.assertIn("0015_mail_deliveries.py", ddl)


if __name__ == "__main__":
    unittest.main()
