"""B132: Idempotency-Key replay on POST /projects (the create endpoint without S31 coverage).

Same key + same payload replays the recorded response and creates nothing twice;
same key + different payload is a 409; no key means every call creates.
POST /agents/instances shares the same replay code path (main.py get/save_idempotency_record);
POST /tasks replay is covered by test_wave7_task_create_idempotency.py (S31).
"""
from __future__ import annotations

import os
import unittest

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/projects"


class TestProjectCreateIdempotency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.email = register(cls.client, "b132")
        cls.h = login(app, cls.email)["h"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _create(self, key_header: str | None, proj_key: str, name: str = "P"):
        headers = dict(self.h)
        if key_header:
            headers["Idempotency-Key"] = key_header
        return self.client.post(URL, json={"key": proj_key, "name": name, "description": ""}, headers=headers)

    def _count(self) -> int:
        r = self.client.get(URL, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return len(r.json()["data"]["items"])

    def test_replay_returns_recorded_response_without_second_create(self) -> None:
        before = self._count()
        r1 = self._create("b132-key-1", "b132-replay")
        self.assertEqual(r1.status_code, 201, r1.text)
        r2 = self._create("b132-key-1", "b132-replay")
        self.assertEqual(r2.status_code, 201, r2.text)
        self.assertEqual(r1.json()["data"]["id"], r2.json()["data"]["id"])
        self.assertEqual(self._count(), before + 1)

    def test_same_key_different_payload_is_409(self) -> None:
        r1 = self._create("b132-key-2", "b132-conflict")
        self.assertEqual(r1.status_code, 201, r1.text)
        r2 = self._create("b132-key-2", "b132-conflict", name="Changed")
        self.assertEqual(r2.status_code, 409, r2.text)

    def test_no_key_creates_each_time(self) -> None:
        before = self._count()
        r1 = self._create(None, "b132-plain-1")
        r2 = self._create(None, "b132-plain-2")
        self.assertEqual(r1.status_code, 201, r1.text)
        self.assertEqual(r2.status_code, 201, r2.text)
        self.assertNotEqual(r1.json()["data"]["id"], r2.json()["data"]["id"])
        self.assertEqual(self._count(), before + 2)


if __name__ == "__main__":
    unittest.main()
