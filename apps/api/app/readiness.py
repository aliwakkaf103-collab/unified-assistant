"""S29: extra readiness facts. Booleans and ages only, never a key or a URL."""

from __future__ import annotations

import os
import time

WORKER_HEARTBEAT_KEY = "ai:worker:heartbeat"


def llm_key_present() -> bool:
    return any(os.getenv(k, "").strip() for k in ("OPENAI_API_KEY", "GEMINI_API_KEY"))


_CACHE: dict = {"at": 0.0, "stamp": None}
_CACHE_TTL_SECONDS = 20.0


def worker_heartbeat_age_seconds(client=None) -> int | None:
    """Seconds since the worker last wrote its heartbeat to Redis; None if none or Redis is unreachable.

    The health check hits this every few seconds on a 0.1 CPU instance, so the raw
    Redis read is cached for 20 s (the age is recomputed from the cached stamp) and
    the socket timeouts are short. A slow Redis must never push /readyz past
    Render's 5 s health-check limit.
    """
    if client is None:
        from app.embedded_worker import local_heartbeat_age_seconds

        local = local_heartbeat_age_seconds()
        if local is not None:
            return local  # in-process worker (A30_EMBEDDED_WORKER): no Redis needed
        now = time.monotonic()
        if now - _CACHE["at"] < _CACHE_TTL_SECONDS:
            stamp = _CACHE["stamp"]
            return None if stamp is None else max(0, int(time.time() - stamp))
        stamp = _read_stamp(None)
        _CACHE["at"], _CACHE["stamp"] = now, stamp
        return None if stamp is None else max(0, int(time.time() - stamp))
    stamp = _read_stamp(client)
    return None if stamp is None else max(0, int(time.time() - stamp))


def _read_stamp(client=None) -> float | None:
    try:
        if client is None:
            import redis  # optional dependency

            url = os.getenv("REDIS_URL", "").strip()
            if not url:
                return None
            client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=0.4, socket_connect_timeout=0.4)
        raw = client.get(WORKER_HEARTBEAT_KEY)
        if not raw:
            return None
        return float(raw)
    except Exception:
        return None
