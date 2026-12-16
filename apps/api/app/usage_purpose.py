"""Purpose labels for model usage.

Every API-side model call is tagged with a purpose (chat reply, chat title, smart search, memory
extraction). The call is buffered per request and written to usage_records at the end of the request,
with agent_key = "purpose:<purpose>". No schema change: the purpose rides in agent_key, and the usage
endpoint exposes it as a separate `purpose` field. Worker rows (agent_key without the prefix) are task runs.
Recording is best effort and never breaks the request.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

PURPOSE_PREFIX = "purpose:"
PURPOSES: tuple[str, ...] = ("chat_reply", "chat_title", "chat_search", "memory_extraction", "task_run")

_buffer: ContextVar[list[tuple[str, Any, Any]] | None] = ContextVar("usage_purpose_buffer", default=None)


def start_buffer() -> None:
    _buffer.set([])


def tracked_generate(router: Any, purpose: str, **kwargs: Any) -> tuple[Any, Any, Any]:
    """router.generate_with_fallback(...) that remembers the call for usage recording."""
    resp, profile, reason = router.generate_with_fallback(**kwargs)
    buf = _buffer.get()
    if buf is not None:
        buf.append((purpose, resp, profile))
    return resp, profile, reason


def flush_usage(conn: Any, *, tenant_id: str, user_id: str | None, project_id: str | None) -> int:
    buf = _buffer.get()
    _buffer.set(None)
    if not buf:
        return 0
    written = 0
    try:
        from app.services.budget import record_actual_usage
        from providers.router import calculate_cost_usd

        for purpose, resp, profile in buf:
            try:
                record_actual_usage(
                    conn,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    project_id=project_id,
                    task_id=None,
                    agent_key=f"{PURPOSE_PREFIX}{purpose}",
                    provider=str(getattr(resp, "provider", "") or getattr(profile, "provider", "unknown")),
                    model=str(getattr(resp, "model", "") or getattr(profile, "model_id", "unknown")),
                    tokens_in=int(getattr(resp, "tokens_in", 0) or 0),
                    tokens_out=int(getattr(resp, "tokens_out", 0) or 0),
                    cost_usd=float(calculate_cost_usd(profile, int(resp.tokens_in or 0), int(resp.tokens_out or 0))),
                    is_actual=bool(getattr(resp, "is_actual_usage", True)),
                )
                written += 1
            except Exception:
                continue
    except Exception:
        return written
    return written


def purpose_of(agent_key: Any) -> str:
    key = str(agent_key or "")
    return key[len(PURPOSE_PREFIX):] if key.startswith(PURPOSE_PREFIX) else "task_run"
