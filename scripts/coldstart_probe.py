#!/usr/bin/env python3
"""H03 Free-tier cold-start probe.

Render free web services sleep after idle time. This measures how long the first
request takes (the cold start) and how long a warm one takes, so the Arabic
"waking up" notice and the smoke timeouts can be tuned from data.

  python scripts/coldstart_probe.py [URL] [--json]

It makes 2 requests per run: not a keepalive (a keepalive needs a ping every few
minutes, which free Actions minutes cannot sustain; see the uptime workflow).
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

DEFAULT_URL = "http://localhost:8000/api/v1/livez"
COLD_THRESHOLD_S = 8.0


def timed_get(url: str, *, timeout: int = 90, opener=urllib.request.urlopen, clock=time.monotonic) -> tuple[int, float]:
    t0 = clock()
    with opener(url, timeout=timeout) as r:
        status = r.status
        r.read(256)
    return status, clock() - t0


def classify(first_s: float, second_s: float) -> dict[str, object]:
    cold = first_s >= COLD_THRESHOLD_S and first_s > 2 * max(second_s, 0.001)
    return {
        "first_seconds": round(first_s, 2),
        "second_seconds": round(second_s, 2),
        "was_cold": cold,
        "cold_start_penalty_seconds": round(max(0.0, first_s - second_s), 2) if cold else 0.0,
    }


def probe(url: str, **kw) -> dict[str, object]:
    s1, t1 = timed_get(url, **kw)
    s2, t2 = timed_get(url, **kw)
    return {"url": url, "status": [s1, s2], **classify(t1, t2)}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    result = probe(args[0] if args else DEFAULT_URL)
    print(json.dumps(result, indent=2) if "--json" in sys.argv else result)
    sys.exit(0 if result["status"] == [200, 200] else 1)
