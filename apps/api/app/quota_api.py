"""S34: graceful LLM-quota exhaustion -> 503 + Retry-After + user-safe body.

The providers package raises LLMQuotaExhausted when the model provider's
balance is depleted or every retry came back 429. This module registers the
exception handler that turns it into a clean 503: no provider message, no
stack, a Retry-After the client can honour, and an error code the web app
maps to a localised "assistant is temporarily unavailable, try again soon".
"""
from __future__ import annotations

from fastapi import FastAPI, Request

from app.envelope import error_response

DEFAULT_RETRY_AFTER_SECONDS = 60


def register_quota_handler(app: FastAPI) -> None:
    from providers.llm import LLMQuotaExhausted

    @app.exception_handler(LLMQuotaExhausted)
    async def llm_quota_exhausted_handler(request: Request, exc: LLMQuotaExhausted):
        retry_after = exc.retry_after_seconds
        if retry_after is None or retry_after <= 0:
            retry_after = DEFAULT_RETRY_AFTER_SECONDS
        resp = error_response(
            request,
            status_code=503,
            code="LLM_QUOTA_EXHAUSTED",
            message="The assistant is temporarily unavailable. Please try again soon.",
        )
        resp.headers["Retry-After"] = str(int(retry_after))
        return resp
