"""H05 Log redaction helper: scrub secret-shaped values before they reach logs.

Wired into ``observability.log_event`` (every event field passes through
``redact_fields``). ``tests/unit/test_log_redaction_h05.py`` audits that no
log call passes a sensitive-looking keyword today.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from policies import SECRET_PATTERNS

SENSITIVE_KEY_RE = re.compile(r"(password|passwd|secret|token|api_?key|authorization|cookie|credential|otp|code_hash|email|recipient)", re.IGNORECASE)
REDACTED = "[REDACTED]"

# Log-only patterns. SECRET_PATTERNS also refuses user content, so these extras live here: connection
# strings with credentials, key/value pairs whose key names a secret, and more provider key shapes.
LOG_ONLY_PATTERNS = [
    (re.compile(r"(?<=://)[^/\s:@]*:[^/\s@]+@"), REDACTED + "@"),  # scheme://user:password@host
    (
        re.compile(r"(?i)\b([\w-]*(?:token|secret|passwd|api[_-]?key|cookie|authorization)[\w-]*)(\s*[:=]\s*)[^\s,;&\"'}]+"),
        r"\1\2" + REDACTED,
    ),
    (re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{20,}"), REDACTED),  # Google OAuth client secret
    (re.compile(r"\bgsk_[A-Za-z0-9]{20,}"), REDACTED),  # Groq
    (re.compile(r"\bre_[A-Za-z0-9]{20,}"), REDACTED),  # Resend
]


def redact_text(text: str) -> str:
    out = text
    for pattern in SECRET_PATTERNS:
        out = pattern.sub(REDACTED, out)
    for pattern, repl in LOG_ONLY_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return redact_fields(value)
    if isinstance(value, (list, tuple)):
        return [_redact_value(v) for v in value]
    return value


def redact_fields(fields: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in fields.items():
        if SENSITIVE_KEY_RE.search(str(key)):
            clean[key] = REDACTED
        else:
            clean[key] = _redact_value(value)
    return clean


_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:code|state|nonce|token|access_token|refresh_token|id_token|password|secret|api_?key|key|reset_token|invite)=)[^&\s\"]*"
)


def redact_query_string(path: str) -> str:
    """Blank the values of secret-bearing query parameters (OAuth code/state, tokens) in a request target."""
    return _SENSITIVE_QUERY_RE.sub(lambda m: m.group(1) + REDACTED, path)


class AccessLogQueryRedactor(logging.Filter):
    """uvicorn.access logs the full request target. OAuth redirects put one-time codes and state in the
    query string, so scrub them before the line reaches any log sink."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], redact_query_string(args[2]), *args[3:])
        elif isinstance(record.msg, str):
            record.msg = redact_query_string(record.msg)
        return True


def install_access_log_redaction() -> None:
    lg = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, AccessLogQueryRedactor) for f in lg.filters):
        lg.addFilter(AccessLogQueryRedactor())
