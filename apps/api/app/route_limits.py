"""S21: one table of per-route rate limits (per client IP, per route name, 60 s sliding window).

Limits sit well above normal use. They are enforced in staging/production only, like the global API limiter,
so dev and tests are unaffected. Override one with ROUTE_LIMIT_<NAME>_PER_MINUTE (for example ROUTE_LIMIT_CHAT_SEND_PER_MINUTE).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from app.rate_limit import SlidingWindowRateLimiter


@dataclass(frozen=True)
class RouteLimit:
    name: str
    method: str
    pattern: re.Pattern[str]
    per_minute: int


def _rl(name: str, method: str, regex: str, per_minute: int) -> RouteLimit:
    env = os.getenv(f"ROUTE_LIMIT_{name.upper()}_PER_MINUTE", "").strip()
    limit = int(env) if env.isdigit() and int(env) > 0 else per_minute
    return RouteLimit(name, method, re.compile(regex), limit)


ROUTE_LIMITS: tuple[RouteLimit, ...] = (
    _rl("auth_login", "POST", r"^/api/v1/auth/session$", 20),
    _rl("email_code_request", "POST", r"^/api/v1/auth/email-code/request$", 10),
    _rl("email_code_verify", "POST", r"^/api/v1/auth/email-code/verify$", 20),
    _rl("upload_document", "POST", r"^/api/v1/documents/upload$", 30),
    _rl("upload_chat_image", "POST", r"^/api/v1/chat/attachments$", 30),
    _rl("voice_transcribe", "POST", r"^/api/v1/chat/transcribe$", 30),
    _rl("voice_tts", "POST", r"^/api/v1/chat/tts$", 60),
    _rl("chat_send", "POST", r"^/api/v1/conversations/[^/]+/messages$", 60),
)

route_limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60)


def match_route_limit(method: str, path: str) -> RouteLimit | None:
    p = path.rstrip("/") or "/"
    for rl in ROUTE_LIMITS:
        if rl.method == method and rl.pattern.match(p):
            return rl
    return None


# Routes that cost real money or storage are limited per signed-in user, so one
# account cannot dodge by rotating IPs and a shared NAT does not throttle others.
USER_KEYED = frozenset({"upload_document", "upload_chat_image", "voice_transcribe", "voice_tts", "chat_send"})


def check_route_limit(method: str, path: str, client_ip: str, user: str | None = None) -> tuple[bool, int, str | None]:
    """Return (allowed, retry_after_seconds, route_name). Unlisted routes are always allowed."""
    rl = match_route_limit(method, path)
    if rl is None:
        return True, 0, None
    subject = user if (user and rl.name in USER_KEYED) else client_ip
    allowed, retry_after = route_limiter.allow(f"route:{rl.name}:{subject}", limit=rl.per_minute)
    return allowed, retry_after, rl.name
