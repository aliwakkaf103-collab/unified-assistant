"""Explicit, read-only citation lookup by DOI; never sends chat context."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote

import httpx
from app.verified_source_reply import safe_provider_label

_BASE = "https://api.crossref.org/works/"
_DOI = r"10\.\d{4,9}/[-._;()/:a-z0-9]+"
_REQUEST = re.compile(rf"^(?P<verb>doi|lookup doi|citation for doi|مرجع doi|ابحث عن doi)\s*:?\s*(?:https://doi\.org/)?(?P<doi>{_DOI})$", re.IGNORECASE)
_LOCK = threading.Lock()
_LAST = float("-inf")
_MAX_BYTES = 256_000


def parse_request(text: str) -> dict[str, str | bool] | None:
    if len(text) > 275:
        return None
    match = _REQUEST.fullmatch(text.strip())
    if not match:
        return None
    doi = match["doi"]
    if any(x in ("", ".", "..") for x in doi.split("/")):
        return None
    return {"doi": doi.lower(), "ar": bool(re.search(r"[\u0600-\u06ff]", match["verb"]))}


def _safe(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return safe_provider_label(value, limit)


def answer(doi: str, ar: bool = False) -> str:
    global _LAST
    unavailable = "ما قدرت اتصل بـ Crossref هلّق." if ar else "Crossref is unavailable right now."
    missing = "ما لقيت هالمعرّف بـ Crossref." if ar else "Crossref has no record for this DOI."
    busy = "Crossref مشغول هلّق، جرّب بعد شوي." if ar else "Crossref lookup is busy. Try again shortly."
    if not re.fullmatch(_DOI, doi, re.IGNORECASE) or len(doi) > 240 or any(x in ("", ".", "..") for x in doi.split("/")):
        return unavailable
    if not _LOCK.acquire(blocking=False):
        return busy
    try:
        now = time.monotonic()
        if now - _LAST < 1:
            return busy
        _LAST = now
        with httpx.stream("GET", _BASE + quote(doi, safe="/"), headers={"Accept": "application/json", "User-Agent": "A30-citation/1.0"}, timeout=5, follow_redirects=False) as response:
            if response.status_code == 404:
                return missing
            if response.status_code == 429:
                _LAST = time.monotonic() + 29
                return busy
            response.raise_for_status()
            raw = bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw) > _MAX_BYTES or time.monotonic() - now > 8:
                    return unavailable
            data = json.loads(raw)
    except (httpx.HTTPError, ValueError):
        return unavailable
    finally:
        _LOCK.release()
    record = data.get("message") if isinstance(data, dict) else None
    if not isinstance(record, dict) or str(record.get("DOI", "")).lower() != doi.lower():
        return unavailable
    titles = record.get("title")
    title = _safe(titles[0], 260) if isinstance(titles, list) and titles else ""
    if not title:
        return unavailable
    dates = record.get("issued")
    parts = dates.get("date-parts") if isinstance(dates, dict) else None
    year = parts[0][0] if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0] else None
    year = f" ({year})" if isinstance(year, int) and 1000 <= year <= 3000 else ""
    stamp = datetime.now(timezone.utc).date().isoformat()
    label = f"المصدر: Crossref، تاريخ التحقق {stamp}" if ar else f"Source: Crossref, checked {stamp} UTC"
    return f"{title}{year}\nhttps://doi.org/{quote(doi, safe='/')}\n{label}"
