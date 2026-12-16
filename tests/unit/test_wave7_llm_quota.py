"""S34: graceful LLM-quota exhaustion.

When every provider is quota-limited, chat must surface a typed
LLMQuotaExhausted that the API maps to 503 + Retry-After + a user-safe
message, instead of a bare 500 or a silently dropped reply.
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

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.quota_api import register_quota_handler  # noqa: E402
from providers.llm import LLMQuotaExhausted  # noqa: E402


def _make_app() -> FastAPI:
    app = FastAPI()
    register_quota_handler(app)

    @app.get("/boom")
    def boom(request: Request):
        raise LLMQuotaExhausted(retry_after_seconds=30)

    return app


class TestQuotaHandler(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(_make_app(), raise_server_exceptions=False)

    def test_maps_to_503_with_retry_after(self) -> None:
        res = self.client.get("/boom")
        self.assertEqual(res.status_code, 503, res.text)
        self.assertEqual(res.headers.get("retry-after"), "30")

    def test_user_safe_message(self) -> None:
        res = self.client.get("/boom")
        body = res.json()
        self.assertEqual(body["error"]["code"], "LLM_QUOTA_EXHAUSTED")
        msg = body["error"]["message"].lower()
        self.assertIn("temporarily", msg)
        self.assertNotIn("stack", msg)
        # No provider internals leak into the envelope.
        self.assertNotIn("openai", msg)
        self.assertNotIn("anthropic", msg)

    def test_default_retry_after(self) -> None:
        app = FastAPI()
        register_quota_handler(app)

        @app.get("/boom2")
        def boom2(request: Request):
            raise LLMQuotaExhausted()

        res = TestClient(app, raise_server_exceptions=False).get("/boom2")
        self.assertEqual(res.headers.get("retry-after"), "60")

    def test_exception_is_typed_not_generic(self) -> None:
        err = LLMQuotaExhausted(retry_after_seconds=5)
        self.assertIsInstance(err, RuntimeError)
        self.assertEqual(err.retry_after_seconds, 5)


if __name__ == "__main__":
    unittest.main()
