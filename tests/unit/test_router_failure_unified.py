"""Unified router behavior: Korona-derived failure classification, cooldowns, honest reasons.

Synthetic providers only; no network or credentials.
"""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/providers",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.failure import HARD_DEAD, REASON_AR, FailureMemory, classify_error  # noqa: E402
from providers.llm import LLMMessage, LLMResponse  # noqa: E402
from providers.router import ModelProfile, ModelRouter  # noqa: E402


class _HttpError(Exception):
    def __init__(self, status_code: int, text: str = ""):
        super().__init__(text or f"status {status_code}")
        self.status_code = status_code


class _Failing:
    def __init__(self, exc: BaseException):
        self.exc = exc

    def generate(self, **kwargs):
        raise self.exc


class _Healthy:
    provider_name = "openai"

    def generate(self, **kwargs):
        return LLMResponse(content="ok", provider="openai", model=kwargs.get("model", "m"), tokens_in=1, tokens_out=1, latency_ms=1)


class TestClassifyError(unittest.TestCase):
    def test_matrix(self) -> None:
        self.assertEqual(classify_error(_HttpError(429)), "quota")
        self.assertEqual(classify_error(Exception("Resource exhausted, try later")), "quota")
        self.assertEqual(classify_error(_HttpError(404, "model not found")), "retired")
        self.assertEqual(classify_error(Exception("model was decommissioned")), "retired")
        self.assertEqual(classify_error(_HttpError(401, "invalid api key")), "auth")
        self.assertEqual(classify_error(_HttpError(403, "forbidden")), "auth")
        self.assertEqual(classify_error(TimeoutError("timed out")), "timeout")
        self.assertEqual(classify_error(Exception("Expecting value: line 1 column 1")), "bad_endpoint")
        self.assertEqual(classify_error(Exception("something odd")), "other")


class TestFailureMemory(unittest.TestCase):
    def test_hard_dead_skips_within_window_only(self) -> None:
        mem = FailureMemory(cooldown_seconds=60)
        mem.record("gemini:m", _HttpError(404, "not found"))
        self.assertTrue(mem.skipped("gemini:m", now=time.monotonic()))
        self.assertFalse(mem.skipped("gemini:m", now=time.monotonic() + 61))

    def test_quota_and_timeout_never_skip(self) -> None:
        mem = FailureMemory()
        mem.record("a:m", _HttpError(429))
        mem.record("b:m", TimeoutError("timed out"))
        self.assertFalse(mem.skipped("a:m"))
        self.assertFalse(mem.skipped("b:m"))

    def test_report_is_honest_and_bilingual(self) -> None:
        mem = FailureMemory()
        mem.record("a:m", _HttpError(404, "not found"))
        ar = mem.report(ar=True)
        en = mem.report(ar=False)
        self.assertEqual(ar["a:m"], REASON_AR["retired"])
        self.assertIn("404", en["a:m"])
        self.assertEqual(set(HARD_DEAD), {"retired", "auth", "bad_endpoint", "empty"})


class TestRouterCooldownIntegration(unittest.TestCase):
    def _router(self, gemini_exc: BaseException) -> ModelRouter:
        catalog = [
            ModelProfile("gemini", "g-cheap", 1, 0.0001, 0.0004, 350),
            ModelProfile("openai", "o-cheap", 1, 0.0001, 0.0004, 350),
        ]
        return ModelRouter(providers={"gemini": _Failing(gemini_exc), "openai": _Healthy()}, catalog=catalog)

    def _candidates(self, router: ModelRouter) -> list[str]:
        cands, _reason = router.select_candidates(task_type="chat_reply", complexity="low", remaining_budget_usd=1.0)
        return [c.model_id for c in cands]

    def test_hard_dead_model_excluded_after_failure(self) -> None:
        router = self._router(_HttpError(404, "not found"))
        self.assertEqual(self._candidates(router), ["g-cheap", "o-cheap"])
        resp, profile, _ = router.generate_with_fallback(
            messages=[LLMMessage(role="user", content="hi")], task_type="chat_reply", remaining_budget_usd=1.0
        )
        self.assertEqual(resp.content, "ok")
        self.assertEqual(profile.provider, "openai")
        # After the hard-dead failure, selection skips the dead model entirely.
        self.assertEqual(self._candidates(router), ["o-cheap"])
        report = router.failure_report(ar=False)
        self.assertIn("gemini:g-cheap", report)
        self.assertIn("404", report["gemini:g-cheap"])

    def test_quota_failure_keeps_model_eligible(self) -> None:
        router = self._router(_HttpError(429))
        router.generate_with_fallback(
            messages=[LLMMessage(role="user", content="hi")], task_type="chat_reply", remaining_budget_usd=1.0
        )
        # Quota is temporary: the model is not skipped, it is retried first next time.
        self.assertEqual(self._candidates(router), ["g-cheap", "o-cheap"])

    def test_all_dead_still_returns_bounded_error(self) -> None:
        catalog = [ModelProfile("gemini", "g-only", 1, 0.0001, 0.0004, 350)]
        router = ModelRouter(providers={"gemini": _Failing(_HttpError(404, "gone"))}, catalog=catalog)
        router.generate_with_fallback  # noqa: B018 - attribute check only
        with self.assertRaises(RuntimeError):
            router.generate_with_fallback(
                messages=[LLMMessage(role="user", content="hi")], task_type="chat_reply", remaining_budget_usd=1.0
            )
        # Even with the only model hard-dead, selection keeps it so the retry is bounded and honest.
        self.assertEqual(self._candidates(router), ["g-only"])


if __name__ == "__main__":
    unittest.main()
