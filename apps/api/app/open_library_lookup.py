"""Open Library book-edition metadata from an explicitly supplied ISBN."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone

import httpx
from app.verified_source_reply import safe_provider_label

_REQUEST = re.compile(r"^(?P<verb>isbn|book isbn|lookup isbn|كتاب isbn|ابحث عن isbn)\s*:?\s*(?P<isbn>[0-9xX -]{10,35})$", re.IGNORECASE)
_KEY = re.compile(r"/books/OL[0-9]+M")
_BASE = "https://openlibrary.org"
_LOCK = threading.Lock()
_LAST = float("-inf")
_CACHE: dict[str, tuple[float, dict]] = {}


def valid_isbn(isbn: str) -> bool:
    if re.fullmatch(r"[0-9]{9}[0-9X]", isbn):
        return sum((10 - i) * (10 if d == "X" else int(d)) for i, d in enumerate(isbn)) % 11 == 0
    return bool(re.fullmatch(r"97[89][0-9]{10}", isbn)) and sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn)) % 10 == 0


def parse_request(text: str) -> dict[str, str | bool] | None:
    if len(text) > 80 or not (match := _REQUEST.fullmatch(text.strip())):
        return None
    isbn = match["isbn"].replace("-", "").replace(" ", "").upper()
    return {"isbn": isbn, "ar": bool(re.search(r"[\u0600-\u06ff]", match["verb"]))}


def _field(value: object, length: int) -> str:
    return safe_provider_label(value, length) if isinstance(value, str) else ""


def answer(isbn: str, ar: bool = False) -> str:
    global _LAST
    unavailable = "ما قدرت اتصل بـ Open Library هلّق." if ar else "Open Library is unavailable right now."
    busy = "Open Library مشغولة هلّق، جرّب بعد شوي." if ar else "Open Library lookup is busy. Try again shortly."
    missing = "ما لقيت هالطبعة بـ Open Library." if ar else "Open Library has no edition for this ISBN."
    if not valid_isbn(isbn):
        return "رقم ISBN مو صالح. تأكّد من الرقم." if ar else "That ISBN is not valid. Check the number."
    key = "ISBN:" + isbn
    if not _LOCK.acquire(blocking=False):
        return busy
    try:
        now = time.monotonic()
        cached = _CACHE.get(isbn)
        if cached and now - cached[0] < 3600:
            record = cached[1]
        else:
            if now - _LAST < 2:
                return busy
            _LAST = now
            with httpx.stream("GET", _BASE + "/api/books", params={"bibkeys": key, "format": "json", "jscmd": "data"}, headers={"Accept": "application/json", "User-Agent": "A30-book-lookup/1.0"}, timeout=5, follow_redirects=False) as response:
                if response.status_code == 429:
                    _LAST = time.monotonic() + 28
                    return busy
                response.raise_for_status()
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 128_000 or time.monotonic() - now > 8:
                        return unavailable
                data = json.loads(raw)
            if not isinstance(data, dict):
                return unavailable
            record = data.get(key)
            if record is None:
                return missing if not data else unavailable
            if not isinstance(record, dict) or not _field(record.get("title"), 240) or not _KEY.fullmatch(record.get("key", "") if isinstance(record.get("key"), str) else ""):
                return unavailable
            if len(_CACHE) >= 100:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[isbn] = (now, record)
    except (httpx.HTTPError, ValueError):
        return unavailable
    finally:
        _LOCK.release()
    names = record.get("authors")
    names = [_field(x.get("name"), 80) for x in names[:4] if isinstance(x, dict)] if isinstance(names, list) else []
    title = _field(record.get("title"), 240)
    by = ("، " if ar else ", ").join(filter(None, names))
    subtitle = f"\n{('المؤلف: ' if ar else 'Author: ')}{by}" if by else ""
    stamp = datetime.now(timezone.utc).date().isoformat()
    label = f"المصدر: Open Library، تاريخ العرض {stamp}" if ar else f"Source: Open Library, shown {stamp} UTC"
    return f"{title}{subtitle}\n{_BASE}{record['key']}\n{label}"
