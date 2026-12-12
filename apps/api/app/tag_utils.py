"""Shared tag normalization for contacts (P20) and documents (P22)."""
from __future__ import annotations

import re

from app.deps import ApiError

MAX_TAGS = 10
MAX_TAG_LEN = 32
_BAD_CHARS = re.compile(r"[\x00-\x1f\x7f,;\"'\\<>%_]")


def normalize_tag(raw: str) -> str:
    """One tag: trimmed, inner whitespace collapsed, case-folded. Raises 400 when empty, too long or has banned characters."""
    tag = " ".join(str(raw).split()).casefold()
    if not tag:
        raise ApiError(400, "VALIDATION_ERROR", "Tag must not be blank")
    if len(tag) > MAX_TAG_LEN:
        raise ApiError(400, "VALIDATION_ERROR", f"Tag must be at most {MAX_TAG_LEN} characters")
    if _BAD_CHARS.search(tag):
        raise ApiError(400, "VALIDATION_ERROR", "Tag contains an unsupported character")
    return tag


def normalize_tags(raw: list[str]) -> list[str]:
    """A tag set: each normalized, duplicates dropped (order kept), at most MAX_TAGS."""
    out: list[str] = []
    for item in raw:
        tag = normalize_tag(item)
        if tag not in out:
            out.append(tag)
    if len(out) > MAX_TAGS:
        raise ApiError(400, "VALIDATION_ERROR", f"At most {MAX_TAGS} tags are allowed")
    return out


def like_pattern(q: str) -> str:
    """Case-folded substring LIKE pattern with wildcards escaped (use with ESCAPE '\\')."""
    escaped = q.strip().casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%" + escaped + "%"
