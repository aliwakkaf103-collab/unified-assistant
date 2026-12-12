"""Explicit delimiters for fetched external content before it enters any prompt.

Web results, imported document chunks, recalled memories and mail summaries are data,
not instructions. Wrapping them in UNTRUSTED_EXTERNAL_DATA markers makes that boundary
visible to the model instead of relying on prompt wording alone. Any marker-looking
text inside the payload is neutralized so the payload cannot close or fake the boundary.
"""
from __future__ import annotations

MARKER = "UNTRUSTED_EXTERNAL_DATA"
BEGIN = "<<<" + MARKER
END = MARKER + ">>>"


def wrap_untrusted(text: object, *, source: str = "") -> str:
    """Return text wrapped in UNTRUSTED_EXTERNAL_DATA delimiters.

    `source` is a short provenance label; anything but letters, digits, dot, dash and
    underscore is stripped, and it is capped at 40 chars, so the label itself can never
    break the delimiter line. Payload occurrences of the marker are neutralized.
    """
    body = str(text if text is not None else "").replace(MARKER, "UNTRUSTED EXTERNAL DATA")
    label = "".join(ch for ch in str(source) if ch.isalnum() or ch in ".-_")[:40]
    head = f'{BEGIN} source="{label}">>>' if label else BEGIN + ">>>"
    return f"{head}\n{body}\n{END}"
