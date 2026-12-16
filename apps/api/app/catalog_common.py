"""Shared helpers for the batch-1 public-source catalogs (50 keyless providers)."""
from __future__ import annotations

import html
import re

from app.verified_source_reply import ProviderStatus, safe_provider_label

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def fail(ar: bool, ar_msg: str, en_msg: str) -> ProviderStatus:
    """An honest, local unavailability status: never a fabricated value."""
    return ProviderStatus(ar_msg if ar else en_msg)


def need(condition: bool) -> None:
    if not condition:
        raise ValueError("provider response failed validation")


def clean(value, limit: int) -> str:
    """External text is data: decode entities, strip controls, bound length."""
    if not isinstance(value, str):
        return ""
    return safe_provider_label(_CONTROL.sub(" ", html.unescape(value)), limit)


def num(value, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError("number out of range")
    return value


def price(text, lo: float = 0.0, hi: float = 1e12) -> str:
    """A decimal string from a provider, validated as a bounded positive number."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,15}([.][0-9]{1,10})?", text):
        raise ValueError("bad price")
    if not lo <= float(text) <= hi:
        raise ValueError("price out of range")
    return text
