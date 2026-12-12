"""Invite uses increment must be atomic: the guarded UPDATE is what enforces
max_uses / revocation when two registrations race the same code."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.db import db_session, init_db, utc_now  # noqa: E402

GUARDED = "UPDATE invite_codes SET uses = uses + 1 WHERE id = ? AND uses < max_uses AND revoked_at IS NULL"


class TestInviteUsesGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _invite(self, slug: str, *, max_uses: int, uses: int, revoked: bool = False) -> str:
        iid = str(uuid4())  # invite_codes.id is uuid on PG
        with db_session() as conn:
            conn.execute(
                "INSERT INTO invite_codes (id, code_hash, note, max_uses, uses, expires_at, revoked_at, created_by, created_at) "
                "VALUES (?, ?, '', ?, ?, NULL, ?, NULL, ?)",
                (iid, f"hash-{slug}", max_uses, uses, utc_now() if revoked else None, utc_now()),
            )
        return iid

    def test_guard_allows_increment_below_max(self) -> None:
        iid = self._invite("below", max_uses=2, uses=1)
        with db_session() as conn:
            res = conn.execute(GUARDED, (iid,))
            self.assertEqual(int(res.rowcount or 0), 1)
            row = conn.execute("SELECT uses FROM invite_codes WHERE id = ?", (iid,)).fetchone()
        self.assertEqual(int(row["uses"]), 2)

    def test_guard_refuses_at_max(self) -> None:
        iid = self._invite("atmax", max_uses=1, uses=1)
        with db_session() as conn:
            res = conn.execute(GUARDED, (iid,))
            self.assertEqual(int(res.rowcount or 0), 0)
            row = conn.execute("SELECT uses FROM invite_codes WHERE id = ?", (iid,)).fetchone()
        self.assertEqual(int(row["uses"]), 1)

    def test_guard_refuses_revoked(self) -> None:
        iid = self._invite("revoked", max_uses=5, uses=0, revoked=True)
        with db_session() as conn:
            res = conn.execute(GUARDED, (iid,))
            self.assertEqual(int(res.rowcount or 0), 0)
            row = conn.execute("SELECT uses FROM invite_codes WHERE id = ?", (iid,)).fetchone()
        self.assertEqual(int(row["uses"]), 0)


if __name__ == "__main__":
    unittest.main()
