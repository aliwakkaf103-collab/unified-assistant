"""P21 contacts CSV import - coverage backfill.

Covers: happy path, dry_run, header/empty validation, per-row rejection reasons,
duplicate skipping (existing + within file), spreadsheet-formula neutralisation,
the 200-row cap, header aliases + delimiter sniffing, and per-user isolation.
"""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import login, register  # noqa: E402


class TestContactsImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "p21alice")
        cls.a = login(app, "p21alice@example.test")
        cls.a_uid = cls.client.get("/api/v1/me", headers=cls.a["h"]).json()["data"]["user"]["id"]
        register(cls.client, "p21bob")
        cls.b = login(app, "p21bob@example.test")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db is not None:
            os.environ["DATABASE_URL"] = cls._old_db

    def _import(self, sess, csv_text, dry_run=False):
        return self.client.post("/api/v1/contacts/import", headers=sess["h"], json={"csv_text": csv_text, "dry_run": dry_run})

    def _names(self, uid):
        with db_session() as conn:
            conn.set_user_context(uid)
            return {r["name"] for r in conn.execute("SELECT name FROM contacts WHERE user_id = ?", (uid,)).fetchall()}

    def test_happy_path_creates_rows(self):
        r = self._import(self.a, "name,email,phone,notes\nHP Sara,hp-sara@example.test,+96399111,clinic\nHP Omar,,+96399222,")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual((d["created"], d["skipped_duplicates"], d["rejected_count"], d["total_rows"]), (2, 0, 0, 2))
        self.assertTrue({"HP Sara", "HP Omar"} <= self._names(self.a_uid))

    def test_dry_run_writes_nothing(self):
        before = len(self._names(self.a_uid))
        r = self._import(self.a, "name,email\nDry Run Person,dry@example.test", dry_run=True)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertTrue(d["dry_run"])
        self.assertEqual(d["created"], 1)
        self.assertEqual(len(self._names(self.a_uid)), before)

    def test_header_validation(self):
        self.assertEqual(self._import(self.a, "email,phone\na@b.co,123").status_code, 400)  # no name column
        self.assertEqual(self._import(self.a, " ").status_code, 400)  # no header at all
        self.assertEqual(self._import(self.a, "").status_code, 422)  # empty fails the contract (min_length)
        self.assertEqual(self._import(self.a, "name,email").status_code, 400)  # header only, no data rows

    def test_row_rejections_carry_row_number_and_reason(self):
        r = self._import(self.a, "name,email,notes\n,no-email-needed\nKhaled,not-an-email\nLongnote,,{notes}".format(notes="n" * 2001))
        self.assertEqual(r.status_code, 200, r.text)
        rejected = {x["row"]: x["reason"] for x in r.json()["data"]["rejected"]}
        self.assertEqual(rejected, {2: "blank_name", 3: "invalid_email", 4: "notes_too_long"})

    def test_duplicates_skipped_never_overwritten(self):
        self._import(self.a, "name,email\nDup Original,dup@example.test")
        r = self._import(self.a, "name,email\nDup Duplicate,dup@example.test\nDup Again,DUP@example.test")
        d = r.json()["data"]
        self.assertEqual((d["created"], d["skipped_duplicates"]), (0, 2))
        with db_session() as conn:
            conn.set_user_context(self.a_uid)
            row = conn.execute("SELECT name FROM contacts WHERE user_id = ? AND email = 'dup@example.test'", (self.a_uid,)).fetchone()
        self.assertEqual(row["name"], "Dup Original")  # original row untouched

    def test_spreadsheet_formula_neutralised(self):
        self._import(self.a, "name,notes\n=HYPERLINK(x),@cmd")
        with db_session() as conn:
            conn.set_user_context(self.a_uid)
            row = conn.execute("SELECT name, notes FROM contacts WHERE user_id = ? AND name LIKE ?", (self.a_uid, "%HYPERLINK%")).fetchone()
        self.assertEqual(row["name"], "'=HYPERLINK(x)")
        self.assertEqual(row["notes"], "'@cmd")

    def test_row_cap_is_413(self):
        rows = "\n".join(f"Person {i},p{i}@example.test" for i in range(201))
        r = self._import(self.a, "name,email\n" + rows)
        self.assertEqual(r.status_code, 413, r.text)

    def test_header_aliases_and_semicolon_delimiter(self):
        r = self._import(self.a, "Full Name;E-Mail;Mobile\nAlias Person;alias@example.test;111")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["created"], 1)

    def test_contacts_are_per_user(self):
        # Bob imports his own contact and never sees Alice's rows in his list.
        self._import(self.b, "name,email\nBob Contact,bob@example.test")
        items = self.client.get("/api/v1/contacts", headers=self.b["h"]).json()["data"]
        names = {c["name"] for c in (items["items"] if isinstance(items, dict) else items)}
        self.assertIn("Bob Contact", names)
        self.assertNotIn("HP Sara", names)


if __name__ == "__main__":
    unittest.main()
