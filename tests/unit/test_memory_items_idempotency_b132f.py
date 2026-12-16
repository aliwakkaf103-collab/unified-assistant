"""B132-followup: Idempotency-Key replay on POST /memory/items.

Same replay semantics as POST /projects (B132): same key + same payload replays
the recorded 201 and stores nothing twice; same key + different payload is 409;
no key means every call creates. The 200 duplicate:true dedup path is not
recorded — a retry of it naturally dedups again, so no record is needed.
"""
from __future__ import annotations

import os
import sqlite3
import unittest

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/memory/items"


class TestMemoryItemsIdempotency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.email = register(cls.client, "b132f")
        cls.h = login(app, cls.email)["h"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _create(self, key_header: str | None, subject: str, content: str):
        headers = dict(self.h)
        if key_header:
            headers["Idempotency-Key"] = key_header
        return self.client.post(
            URL,
            json={"subject": subject, "memory_type": "semantic", "category": "fact", "content": content, "source": "t"},
            headers=headers,
        )

    def _count_subject(self, subject: str) -> int:
        # Direct DB count: export hides auto-rejected rows and search is embedding-ranked;
        # this test DB belongs to this file alone, so the subject filter is enough.
        with sqlite3.connect(DB_FILE) as conn:
            return conn.execute("SELECT count(*) FROM memory_items WHERE subject = ?", (subject,)).fetchone()[0]

    def test_replay_returns_recorded_response_without_second_create(self) -> None:
        r1 = self._create("b132f-key-1", "b132f_replay", "first stored fact")
        self.assertEqual(r1.status_code, 201, r1.text)
        r2 = self._create("b132f-key-1", "b132f_replay", "first stored fact")
        self.assertEqual(r2.status_code, r1.status_code, r2.text)
        self.assertEqual(r2.json()["data"], r1.json()["data"])
        self.assertEqual(self._count_subject("b132f_replay"), 1)

    def test_same_key_different_payload_is_409(self) -> None:
        r1 = self._create("b132f-key-2", "b132f_conflict", "original fact")
        self.assertEqual(r1.status_code, 201, r1.text)
        r2 = self._create("b132f-key-2", "b132f_conflict", "edited fact")
        self.assertEqual(r2.status_code, 409, r2.text)
        self.assertEqual(r2.json()["error"]["code"], "CONFLICT")

    def test_no_key_creates_each_time(self) -> None:
        r1 = self._create(None, "b132f_nokey", "fact one")
        r2 = self._create(None, "b132f_nokey", "fact two")
        self.assertEqual(r1.status_code, 201, r1.text)
        self.assertEqual(r2.status_code, 201, r2.text)
        self.assertNotEqual(r1.json()["data"]["id"], r2.json()["data"]["id"])
        self.assertEqual(self._count_subject("b132f_nokey"), 2)


if __name__ == "__main__":
    unittest.main()
