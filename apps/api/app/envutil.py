"""Read numbers from environment variables without ever crashing at import time.
A typo in a hosting dashboard ("15m", an empty value) used to stop the whole API from booting; now the default is used."""
from __future__ import annotations

import math
import os


def env_float(name: str, default: float, lo: float | None = None, hi: float | None = None) -> float:
    raw = os.getenv(name)
    try:
        v = float(str(raw).strip()) if raw is not None and str(raw).strip() != "" else float(default)
        if math.isnan(v) or math.isinf(v):
            v = float(default)
    except ValueError:
        v = float(default)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def env_int(name: str, default: int, lo: int | None = None, hi: int | None = None) -> int:
    return int(env_float(name, default, lo, hi))
