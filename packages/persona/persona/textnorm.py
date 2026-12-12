"""Arabic text normalization for command/intent matching (ported from Korona).

Strips diacritics/tatweel and unifies letter variants so commands match
however the user types them. Matching only: the original text is kept for
everything else.
"""
from __future__ import annotations

import re

_TASHKEEL = re.compile(r"[ؐ-ًؚ-ٰٟـ]")
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي",
                      "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9"})


def normalize_ar(text: str) -> str:
    """Strip diacritics/tatweel and unify letter variants for matching."""
    return _TASHKEEL.sub("", text).translate(_MAP)
