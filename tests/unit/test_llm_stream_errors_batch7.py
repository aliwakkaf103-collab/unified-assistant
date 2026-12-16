from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from providers import llm  # noqa: E402
from providers.llm import GeminiLLMProvider, LLMMessage, LLMQuotaExhausted, OpenAILLMProvider  # noqa: E402


def _patch(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(llm.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "transport"}))


def _gemini():
    return GeminiLLMProvider("k")


def _openai():
    return OpenAILLMProvider("k")


def _stream(p):
    return list(p.stream(messages=[LLMMessage(role="user", content="hi")]))


@pytest.mark.parametrize("make", [_gemini, _openai])
def test_stream_429_becomes_quota_exhausted_with_retry_after(monkeypatch, make):
    _patch(monkeypatch, lambda req: httpx.Response(429, headers={"Retry-After": "7"}, json={"error": {"message": "secret provider text"}}))
    with pytest.raises(LLMQuotaExhausted) as e:
        _stream(make())
    assert e.value.retry_after_seconds == 7.0
    assert "secret" not in str(e.value)


@pytest.mark.parametrize("make", [_gemini, _openai])
def test_stream_429_without_header(monkeypatch, make):
    _patch(monkeypatch, lambda req: httpx.Response(429))
    with pytest.raises(LLMQuotaExhausted) as e:
        _stream(make())
    assert e.value.retry_after_seconds is None


@pytest.mark.parametrize("make", [_gemini, _openai])
def test_stream_500_is_a_short_runtime_error_not_httpx(monkeypatch, make):
    _patch(monkeypatch, lambda req: httpx.Response(500, text="provider stack trace"))
    with pytest.raises(RuntimeError) as e:
        _stream(make())
    assert not isinstance(e.value, httpx.HTTPStatusError)
    assert "HTTP 500" in str(e.value) and "stack" not in str(e.value)


def test_stream_ok_still_yields(monkeypatch):
    body = 'data: {"candidates":[{"content":{"parts":[{"text":"hel"}]}}]}\n\ndata: {"candidates":[{"content":{"parts":[{"text":"lo"}]}}]}\n\n'
    _patch(monkeypatch, lambda req: httpx.Response(200, text=body))
    assert "".join(_stream(_gemini())) == "hello"
