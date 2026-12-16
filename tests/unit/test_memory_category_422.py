"""Pin: POST /memory/items rejects service-only categories with a clean 422.

The freshness service (E10) has thresholds for categories "task" and "project",
but the PG CHECK constraint allows only preference/fact/project_context/
instruction/reference, and the request contract matches the CHECK. A "task" or
"project" category must fail validation (422), never reach the INSERT (500).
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

URL = "/api/v1/memory/items"


class TestMemoryCategory422(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.email = register(cls.client, "cat422")
        cls.h = login(app, cls.email)["h"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def test_service_only_categories_are_422_not_500(self) -> None:
        for category in ("task", "project"):
            r = self.client.post(
                URL,
                json={"subject": "cat422", "memory_type": "semantic", "category": category, "content": "some durable fact", "source": "t"},
                headers=self.h,
            )
            self.assertEqual(r.status_code, 422, f"{category}: {r.text}")
            self.assertIn("category", r.text)


if __name__ == "__main__":
    unittest.main()
