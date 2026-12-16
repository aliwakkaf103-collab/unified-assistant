"""Unified /model probe: live per-model answers with honest reasons, plus the Telegram surface.

Synthetic providers; no network or credentials.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.llm import LLMResponse  # noqa: E402
from providers.router import ModelProfile, ModelRouter  # noqa: E402


class _Ok:
    provider_name = "openai"

    def generate(self, **kwargs):
        return LLMResponse(content="pong", provider="openai", model=kwargs.get("model", "gpt-4o-mini"), tokens_in=1, tokens_out=1, latency_ms=1)


class _Quota:
    provider_name = "gemini"

    def generate(self, **kwargs):
        exc = Exception("rate limit")
        exc.status_code = 429
        raise exc


class _Gone:
    provider_name = "gone"

    def generate(self, **kwargs):
        exc = Exception("model not found")
        exc.status_code = 404
        raise exc


def _router() -> ModelRouter:
    catalog = [
        ModelProfile("gemini", "gemini-3.5-flash-lite", 2, 0.00015, 0.0006, 600),
        ModelProfile("openai", "gpt-4o-mini", 2, 0.00015, 0.0006, 500),
        ModelProfile("gone", "gone-1", 1, 0.0001, 0.0002, 300),
        ModelProfile("unconfigured", "never-1", 1, 0.0001, 0.0002, 300),
    ]
    return ModelRouter(providers={"gemini": _Quota(), "openai": _Ok(), "gone": _Gone()}, catalog=catalog)


class TestProbe(unittest.TestCase):
    def test_probe_reports_ok_and_honest_reasons(self) -> None:
        results = _router().probe()
        by_model = {r["model_id"]: r for r in results}
        self.assertNotIn("never-1", by_model, "unconfigured providers are not probed")
        self.assertTrue(by_model["gpt-4o-mini"]["ok"])
        self.assertFalse(by_model["gemini-3.5-flash-lite"]["ok"])
        self.assertIn("429", by_model["gemini-3.5-flash-lite"]["reason_en"])
        self.assertIn("الحصة", by_model["gemini-3.5-flash-lite"]["reason_ar"])
        self.assertFalse(by_model["gone-1"]["ok"])
        self.assertIn("404", by_model["gone-1"]["reason_en"])

    def test_probe_records_failures_for_cooldown(self) -> None:
        router = _router()
        router.probe()
        self.assertTrue(router.failures.skipped("gone:gone-1"))
        self.assertFalse(router.failures.skipped("gemini:gemini-3.5-flash-lite"), "quota never skips")


class TestModelCommandSurface(unittest.TestCase):
    def test_telegram_live_probe_formats_results(self) -> None:
        from app import telegram_channel as tg

        with mock.patch("app.conversations_api._get_chat_router", return_value=_router()):
            text = tg._model_probe_text(ar=True, live=True)
        self.assertIn("✅ openai:gpt-4o-mini", text)
        self.assertIn("❌ gone:gone-1", text)
        self.assertIn("انسحب", text)
        self.assertNotIn("never-1", text)

    def test_default_status_makes_no_provider_calls(self) -> None:
        from app import telegram_channel as tg

        router = _router()
        calls: list[str] = []
        for prov in router.providers.values():
            orig = prov.generate
            prov.generate = lambda **kw: (calls.append("called"), orig(**kw))[1]  # type: ignore[method-assign]
        with mock.patch("app.conversations_api._get_chat_router", return_value=router):
            text = tg._model_probe_text(ar=True)
        self.assertEqual(calls, [], "default /model must not call any provider")
        self.assertIn("openai:gpt-4o-mini", text)
        self.assertIn("مو مضبوط", text)  # unconfigured provider shown without probing
        self.assertIn("/model probe", text)

    def test_router_status_marks_cooldown_and_reasons(self) -> None:
        router = _router()
        router.probe()  # record failures once (explicit live call)
        calls: list[str] = []
        for prov in router.providers.values():
            orig = prov.generate
            prov.generate = lambda **kw: (calls.append("called"), orig(**kw))[1]  # type: ignore[method-assign]
        status = router.status()
        self.assertEqual(calls, [], "status() must be network-free")
        by_model = {r["model_id"]: r for r in status}
        self.assertTrue(by_model["gone-1"]["cooldown_skip"])
        self.assertIn("404", by_model["gone-1"]["last_failure_en"])
        self.assertFalse(by_model["gemini-3.5-flash-lite"]["cooldown_skip"])
        self.assertFalse(by_model["never-1"]["configured"])


if __name__ == "__main__":
    unittest.main()
