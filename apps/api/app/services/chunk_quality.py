"""E09 Document chunking quality check: report chunks that will retrieve badly."""

from __future__ import annotations

import hashlib
from typing import Any

MIN_CHARS = 40
MAX_CHARS = 4000


def check_chunks(chunks: list[str], *, min_chars: int = MIN_CHARS, max_chars: int = MAX_CHARS) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for i, text in enumerate(chunks):
        body = (text or "").strip()
        if not body:
            issues.append({"index": i, "issue": "empty"})
            continue
        if len(body) < min_chars:
            issues.append({"index": i, "issue": "too_short", "chars": len(body)})
        if len(body) > max_chars:
            issues.append({"index": i, "issue": "too_long", "chars": len(body)})
        if body.count("\ufffd") > 0:
            issues.append({"index": i, "issue": "replacement_characters"})
        digest = hashlib.sha256(" ".join(body.split()).lower().encode("utf-8")).hexdigest()
        if digest in seen:
            issues.append({"index": i, "issue": "duplicate_of", "of": seen[digest]})
        else:
            seen[digest] = i
    bad = {x["index"] for x in issues}
    total = len(chunks)
    return {"total": total, "issues": issues, "ok": not issues,
            "good_ratio": round((total - len(bad)) / total, 3) if total else 1.0}
