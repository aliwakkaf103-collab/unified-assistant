from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol

import httpx


@dataclass(frozen=True)
class LLMMessage:
    role: str  # system | user | assistant | tool
    content: str
    images: tuple = ()  # ((mime_type, base64_data), ...) for vision-capable providers


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    is_actual_usage: bool = True


class LLMProvider(Protocol):
    provider_name: str

    def generate(
        self,
        *,
        messages: list[LLMMessage],
        model: str,
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse: ...

    def stream(
        self,
        *,
        messages: list[LLMMessage],
        model: str,
        timeout_seconds: float = 30.0,
    ) -> Iterator[str]: ...


def _post_with_retry(
    url: str,
    *,
    headers: dict[str, str],
    json_body: dict[str, Any],
    timeout_seconds: float,
    max_retries: int = 5,
) -> dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=json_body)
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            response = exc.response
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            error_code = str(error.get("code") or error.get("type") or "")
            error_message = str(error.get("message") or response.text[:1200])

            # A depleted OpenAI balance cannot be fixed by retrying; fail fast
            # with the provider's actionable message and avoid wasting requests.
            if error_code in {"insufficient_quota", "credit_balance_exhausted"}:
                raise LLMQuotaExhausted("LLM provider quota exhausted") from exc

            if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries:
                retry_after = response.headers.get("Retry-After", "")
                delay: float | None = None
                try:
                    delay = float(retry_after)
                except (TypeError, ValueError):
                    delay = None
                if delay is None:
                    match = re.search(r"retry in ([0-9]+(?:\.[0-9]+)?)s", error_message, re.IGNORECASE)
                    if match:
                        delay = float(match.group(1))
                if delay is None:
                    delay = min(0.5 * (2**attempt), 60.0)
                time.sleep(min(max(delay, 0.5), 90.0))
                continue
            detail = error_message[:1200].replace("\n", " ")
            if response.status_code == 429:
                # Every retry came back rate-limited: the provider is out of
                # capacity for us right now. Surface as quota exhaustion so the
                # API answers 503 + Retry-After instead of a bare 500.
                retry_after_hdr = response.headers.get("Retry-After", "")
                try:
                    retry_seconds: float | None = float(retry_after_hdr)
                except (TypeError, ValueError):
                    retry_seconds = None
                raise LLMQuotaExhausted("LLM provider rate limit persisted after retries", retry_after_seconds=retry_seconds) from exc
            raise RuntimeError(
                f"LLM provider HTTP {response.status_code} after retries: {detail}"
            ) from exc
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(min(0.5 * (2**attempt), 30.0))
                continue
            raise RuntimeError(f"LLM provider request failed after retries: {type(exc).__name__}") from exc
    raise RuntimeError(f"LLM provider failed: {last_exc}")


class OpenAILLMProvider:
    """Real OpenAI Chat Completions adapter (supports JSON mode, tool calling, and streaming)."""

    provider_name = "openai"

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1") -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def generate(
        self,
        *,
        messages: list[LLMMessage],
        model: str = "gpt-4o-mini",
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        t0 = time.monotonic()
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if tools:
            body["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
                for t in tools
            ]

        data = _post_with_retry(
            f"{self._base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            json_body=body,
            timeout_seconds=timeout_seconds,
        )
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        usage = data.get("usage") or {}
        latency_ms = int((time.monotonic() - t0) * 1000)
        return LLMResponse(
            content=msg.get("content") or "",
            provider=self.provider_name,
            model=model,
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
            latency_ms=latency_ms,
            tool_calls=msg.get("tool_calls") or [],
            is_actual_usage=True,
        )

    def stream(
        self,
        *,
        messages: list[LLMMessage],
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 30.0,
    ) -> Iterator[str]:
        body = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
        }
        with httpx.Client(timeout=timeout_seconds) as client:
            with client.stream(
                "POST",
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                json=body,
            ) as resp:
                _raise_for_stream_status(resp)
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    chunk = line.removeprefix("data: ").strip()
                    if chunk == "[DONE]":
                        break
                    delta = ((json.loads(chunk).get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if delta:
                        yield delta


class GeminiLLMProvider:
    """Real Google Gemini generateContent adapter (supports JSON mode, tool calling, and streaming)."""

    provider_name = "gemini"

    def __init__(self, api_key: str, base_url: str = "https://generativelanguage.googleapis.com/v1beta") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def generate(
        self,
        *,
        messages: list[LLMMessage],
        model: str = "gemini-flash-latest",
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        t0 = time.monotonic()
        sys_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}]
                + [{"inline_data": {"mime_type": mt, "data": b64}} for mt, b64 in (getattr(m, "images", ()) or ())],
            }
            for m in messages
            if m.role != "system"
        ]
        body: dict[str, Any] = {"contents": contents}
        if sys_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n".join(sys_parts)}]}
        if json_mode:
            body["generationConfig"] = {"responseMimeType": "application/json"}
        if tools:
            body["tools"] = [
                {"functionDeclarations": [{"name": t.name, "description": t.description, "parameters": t.parameters} for t in tools]}
            ]

        url = f"{self._base_url}/models/{model}:generateContent"
        data = _post_with_retry(
            url,
            headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
            json_body=body,
            timeout_seconds=timeout_seconds,
        )
        cand = (data.get("candidates") or [{}])[0]
        parts = cand.get("content", {}).get("parts", [])
        text_parts = [p["text"] for p in parts if "text" in p]
        tool_calls = [
            {"type": "function", "function": {"name": p["functionCall"]["name"], "arguments": json.dumps(p["functionCall"].get("args", {}))}}
            for p in parts
            if "functionCall" in p
        ]
        usage = data.get("usageMetadata", {})
        latency_ms = int((time.monotonic() - t0) * 1000)
        return LLMResponse(
            content="\n".join(text_parts),
            provider=self.provider_name,
            model=model,
            tokens_in=int(usage.get("promptTokenCount", 0)),
            tokens_out=int(usage.get("candidatesTokenCount", 0)),
            latency_ms=latency_ms,
            tool_calls=tool_calls,
            is_actual_usage=True,
        )

    def stream(
        self,
        *,
        messages: list[LLMMessage],
        model: str = "gemini-flash-latest",
        timeout_seconds: float = 30.0,
    ) -> Iterator[str]:
        contents = [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]} for m in messages if m.role != "system"]
        url = f"{self._base_url}/models/{model}:streamGenerateContent?alt=sse"
        with httpx.Client(timeout=timeout_seconds) as client:
            with client.stream(
                "POST",
                url,
                headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                json={"contents": contents},
            ) as resp:
                _raise_for_stream_status(resp)
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    chunk = json.loads(line.removeprefix("data: ").strip())
                    for part in (chunk.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
                        if "text" in part:
                            yield part["text"]


class MockLLMProvider:
    """Development/test-only deterministic provider. Strictly forbidden in staging/production."""

    provider_name = "mock"

    def __init__(self) -> None:
        if os.getenv("APP_ENV", "development").lower() in {"production", "staging"}:
            raise RuntimeError("MockLLMProvider is forbidden in staging/production.")

    def generate(
        self,
        *,
        messages: list[LLMMessage],
        model: str = "mock-v1",
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        content = json.dumps({"summary": last_user[:120]}) if json_mode else f"[DevMock:{model}] {last_user[:160]}"
        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=model,
            tokens_in=max(10, len(last_user) // 4),
            tokens_out=32,
            latency_ms=5,
            is_actual_usage=False,
        )

    def stream(self, *, messages: list[LLMMessage], model: str = "mock-v1", timeout_seconds: float = 30.0) -> Iterator[str]:
        yield self.generate(messages=messages, model=model).content


def _raise_for_stream_status(resp: "httpx.Response") -> None:
    """Streaming calls skipped the retry and quota handling of _post_with_retry, so a provider 429 escaped as a raw
    HTTPStatusError (the top error in the weekly digest). Map it the same way: 429 is quota exhaustion with Retry-After,
    other errors are a short RuntimeError with no provider text."""
    if resp.status_code < 400:
        return
    if resp.status_code == 429:
        try:
            wait: float | None = float(resp.headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            wait = None
        raise LLMQuotaExhausted("LLM provider rate limit on stream", retry_after_seconds=wait)
    raise RuntimeError(f"LLM provider HTTP {resp.status_code} on stream")


class LLMQuotaExhausted(RuntimeError):
    """S34: the LLM provider cannot serve us (balance empty or sustained 429).

    Carries no provider text: the API layer maps it to a user-safe 503 with
    Retry-After, so provider internals never leak into a response body.
    """

    def __init__(self, message: str = "LLM provider quota exhausted", *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
