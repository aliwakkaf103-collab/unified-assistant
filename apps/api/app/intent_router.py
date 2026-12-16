"""Conservative intent hints, never authorization to execute an action."""
from __future__ import annotations

import re

_SEARCH = re.compile(r'(?:search for|search the web for|look up|ابحث عن|دور على|دوّر على)\s+\S', re.I)
_ACTION = re.compile(r'(?:open|send|remind|book|order|delete|call|افتح|ابعت|أرسل|ذكرني|ذكّرني|احجز|احذف|اتصل)\s+\S', re.I)
_NEGATION = re.compile(r"^(?:do not|don't|never|لا|ما بدّي|ما بدي)\b", re.I)


def classify(text: str) -> str:
    """Emit a coarse routing signal. Existing confirmation and permission paths own effects."""
    if not isinstance(text, str) or len(text) > 4000:
        return 'chat'
    phrase = ' '.join(text.strip().split())
    if not phrase or _NEGATION.match(phrase):
        return 'chat'
    if _SEARCH.match(phrase):
        return 'search'
    if not phrase.endswith(('?', '؟')) and _ACTION.match(phrase):
        return 'action_candidate'
    return 'chat'
