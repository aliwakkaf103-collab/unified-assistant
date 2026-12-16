"""Unified per-user model pins: stored per tenant+user, tried first, graceful fallback.

Synthetic providers only; no network or credentials.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

_TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{_TEST_DB_FILE.name}"

from app import model_pins  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from providers.llm import LLMMessage, LLMResponse  # noqa: E402
from providers.router import ModelProfile, ModelRouter  # noqa: E402

NOW = "2026-12-12T00:00:00Z"


class _Flaky:
    provider_name = "gemini"

    def generate(self, **kwargs):
        exc = Exception("rate limit")
        exc.status_code = 429
        raise exc


class _Healthy:
    provider_name = "openai"

    def generate(self, **kwargs):
        return LLMResponse(content="ok", provider="openai", model=kwargs.get("model", "gpt-4o-mini"), tokens_in=1, tokens_out=1, latency_ms=1)


class TestModelPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        with db_session() as c:
            c.execute("INSERT INTO tenants (id, slug, name, created_at, updated_at) VALUES ('t', 't', 't', ?, ?)", (NOW, NOW))
            c.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES ('u1', 'p1@example.test', 'p', 'x', ?, ?)", (NOW, NOW))
            c.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES ('u2', 'p2@example.test', 'p', 'x', ?, ?)", (NOW, NOW))

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        os.path.exists(_TEST_DB_FILE.name) and os.remove(_TEST_DB_FILE.name)

    def test_pin_roundtrip_and_isolation(self) -> None:
        with db_session() as c:
            self.assertIsNone(model_pins.get_pin(c, "t", "u1"))
            model_pins.set_pin(c, "t", "u1", "gemini-3.5-flash-lite")
            self.assertEqual(model_pins.get_pin(c, "t", "u1"), "gemini-3.5-flash-lite")
            self.assertIsNone(model_pins.get_pin(c, "t", "u2"), "pins must be per user")
            model_pins.set_pin(c, "t", "u1", "gpt-4o-mini")
            self.assertEqual(model_pins.get_pin(c, "t", "u1"), "gpt-4o-mini", "re-pin updates in place")
            self.assertTrue(model_pins.clear_pin(c, "t", "u1"))
            self.assertIsNone(model_pins.get_pin(c, "t", "u1"))

    def test_router_prefers_pinned_then_falls_back(self) -> None:
        catalog = [
            ModelProfile("gemini", "gemini-3.5-flash-lite", 2, 0.00015, 0.0006, 600),
            ModelProfile("openai", "gpt-4o-mini", 2, 0.00015, 0.0006, 500),
        ]
        router = ModelRouter(providers={"gemini": _Flaky(), "openai": _Healthy()}, catalog=catalog)
        # Pinned to the flaky gemini model: it is tried first, fails (quota, no
        # skip), and the healthy fallback still answers.
        resp, profile, _ = router.generate_with_fallback(
            messages=[LLMMessage(role="user", content="hi")],
            task_type="chat_reply",
            remaining_budget_usd=1.0,
            pinned_model="gemini-3.5-flash-lite",
        )
        self.assertEqual(resp.content, "ok")
        self.assertEqual(profile.provider, "openai")
        # Quota failure never skips: the pin is still honored first next time.
        cands, _ = router.select_candidates(task_type="chat_reply", complexity="low", remaining_budget_usd=1.0, pinned_model="gemini-3.5-flash-lite")
        self.assertEqual(cands[0].model_id, "gemini-3.5-flash-lite")

    def test_unknown_pin_is_ignored(self) -> None:
        catalog = [ModelProfile("openai", "gpt-4o-mini", 2, 0.00015, 0.0006, 500)]
        router = ModelRouter(providers={"openai": _Healthy()}, catalog=catalog)
        resp, profile, _ = router.generate_with_fallback(
            messages=[LLMMessage(role="user", content="hi")],
            task_type="chat_reply",
            remaining_budget_usd=1.0,
            pinned_model="no-such-model",
        )
        self.assertEqual(resp.content, "ok")


if __name__ == "__main__":
    unittest.main()
