"""Unified slice: the reply-language hint reaches the chat system prompt.

English input asks for an English reply, Arabizi input for Arabic script,
formal Arabic for simple Syrian - the ported Korona language layer prepends
its hint to the system prompt on the shared reply path. Synthetic identities;
the model call is captured, not made.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

import app.conversations_api as conv_api  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestLanguageHintWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-langhint"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Xq9#mZ2vL8pWfT4!",
                "display_name": "Lang",
                "tenant_name": "Lang WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _post_and_capture_system(self, text: str) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        captured: dict[str, str] = {}

        class _Resp:
            content = "captured"

        def _gen(router, purpose, **kwargs):
            captured["system"] = kwargs["messages"][0].content
            return _Resp(), None, None

        with (
            mock.patch.object(conv_api, "tracked_generate", side_effect=_gen),
            mock.patch.object(conv_api, "maybe_autotitle", return_value=None),
            mock.patch.object(conv_api, "_extract_memory_candidates", return_value=[]),
        ):
            posted = c.post(
                f"/api/v1/conversations/{conv.json()['data']['id']}/messages",
                json={"content": text},
                headers=self.headers,
            )
        self.assertEqual(posted.status_code, 202, posted.text)
        return captured.get("system", "")

    def test_english_input_hints_english_reply(self) -> None:
        system = self._post_and_capture_system("please explain how photosynthesis works")
        self.assertIn("بالإنجليزي", system)

    def test_arabizi_input_hints_arabic_script_reply(self) -> None:
        system = self._post_and_capture_system("shu ra2yak bi hal mawdu3 l yalli katabto")
        self.assertIn("Arabizi", system)


if __name__ == "__main__":
    unittest.main()
