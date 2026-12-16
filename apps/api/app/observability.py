from __future__ import annotations

import json
import logging
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Iterator
from uuid import uuid4

_logger = logging.getLogger("a30.platform")
if not _logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(handler)
    _logger.setLevel(logging.INFO)


def log_event(event: str, **fields: Any) -> None:
    from app.log_redaction import redact_fields

    record = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "event": event,
        **redact_fields({k: v for k, v in fields.items() if v is not None}),
    }
    _logger.info(json.dumps(record, ensure_ascii=False, default=str))


def extract_trace_id(traceparent: str | None) -> str:
    """Extract W3C traceparent trace_id or generate a 32-hex trace_id."""
    if traceparent:
        parts = traceparent.strip().split("-")
        # Must be exactly 32 lowercase hex chars per W3C; anything else is
        # attacker-controlled text we would echo into the X-Trace-Id header.
        if len(parts) == 4 and len(parts[1]) == 32 and all(c in "0123456789abcdef" for c in parts[1]):
            return parts[1]
    return uuid4().hex


@contextmanager
def start_span(name: str, *, trace_id: str | None = None, **attrs: Any) -> Iterator[dict[str, Any]]:
    tid = trace_id or uuid4().hex
    span_id = uuid4().hex[:16]
    started = time.perf_counter()
    span = {"trace_id": tid, "span_id": span_id, "name": name, "attributes": attrs}
    try:
        yield span
    finally:
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        log_event("otel.span", trace_id=tid, span_id=span_id, span_name=name, duration_ms=duration_ms, **attrs)


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: Counter[str] = Counter()

    def inc(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] += amount

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counters)

    def to_prometheus_text(self) -> str:
        snap = self.snapshot()
        lines = [
            "# HELP a30_platform_counter_total Platform runtime counters",
            "# TYPE a30_platform_counter_total counter",
        ]
        for key in sorted(snap.keys()):
            safe_key = key.replace(".", "_").replace("-", "_")
            lines.append(f'a30_platform_counter_total{{metric="{safe_key}"}} {snap[key]}')
        return "\n".join(lines) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()


metrics = MetricsRegistry()
