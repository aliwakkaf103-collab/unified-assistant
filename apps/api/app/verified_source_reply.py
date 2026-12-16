"""Provenance for direct, read-only replies sourced outside A30."""
import os
import re
import unicodedata

from app.catalog_scope_hold import PUBLIC_ALLOWLIST_MAX_CHARS
from app.helpers import parse_json_field

KIND = 'external_provider_reply'
STATUS_KIND = 'public_lookup_status'
PLACEHOLDER = '[A read-only external lookup result was displayed; its content is omitted from model history.]'


class ProviderReply(str):
    def __new__(cls, text: str, provider: str):
        value = super().__new__(cls, text)
        value.provider = provider
        return value


class ProviderStatus(str):
    """Local reply, not evidence from the provider."""


def has_provenance(attachments) -> bool:
    items = parse_json_field(attachments, default=[])
    return isinstance(items, list) and any(isinstance(x, dict) and x.get('type') == 'grounding_source' and x.get('kind') == KIND for x in items)


def export_source(sender_type, attachments) -> dict[str, str] | None:
    """Only server-stored provenance on assistant messages can label an export."""
    if sender_type != 'agent':
        return None
    try:
        values = parse_json_field(attachments, default=[])
    except (TypeError, ValueError):
        return None
    if not isinstance(values, list):
        return None
    matches=[a for a in values if isinstance(a,dict) and a.get('type')=='grounding_source' and a.get('kind')==KIND]
    if not matches:
        return None
    raw=matches[0].get('label') if len(matches)==1 else None
    label=safe_provider_label(raw,96) if isinstance(raw,str) else ''
    return {'kind':KIND,'label':label or 'External public source'}


def for_history(row) -> str:
    from app.gmail_draft_chat import HISTORY_MARK, HISTORY_PLACEHOLDER

    items = parse_json_field(row['attachments'], default=[])
    if isinstance(items, list) and any(isinstance(x, dict) and x.get('type') == HISTORY_MARK for x in items):
        return HISTORY_PLACEHOLDER
    from app.public_browser_fixture import KIND as BROWSER_FIXTURE_KIND, LIVE_KIND as BROWSER_LIVE_KIND
    if row['sender_type'] != 'user' and isinstance(items,list) and any(isinstance(x,dict)
            and x.get('type')=='grounding_source' and x.get('kind') in {BROWSER_FIXTURE_KIND,BROWSER_LIVE_KIND} for x in items):
        return '[Local browser rehearsal result omitted from model history.]'
    if row['sender_type'] != 'user' and has_provenance(row['attachments']):
        return PLACEHOLDER
    return str(row['content'])


def safe_provider_label(value: str, limit: int) -> str:
    plain = re.sub(r"<[^>]*>", " ", value)
    plain = "".join(c for c in plain if not unicodedata.category(c).startswith("C") or c.isspace())
    plain = re.sub(r"(?:https?://|www\.)[^\s]+", "[link omitted]", plain, flags=re.IGNORECASE)
    return " ".join(plain.split())[:limit]


def lookups_enabled() -> bool:
    """Default-off production boundary. Enabling needs a separate rollout decision."""
    return os.getenv("A30_PUBLIC_PROVIDER_LOOKUPS", "").strip().lower() in {"1", "true"}


def provider_allowlist() -> frozenset[str]:
    """Production ingress requires an explicit list; no wildcard or implicit all."""
    if not lookups_enabled():
        return frozenset()
    raw = os.getenv('A30_PUBLIC_PROVIDER_ALLOWLIST', '')
    if len(raw) > PUBLIC_ALLOWLIST_MAX_CHARS:
        return frozenset()
    tokens = frozenset(token.strip().lower() for token in raw.split(',') if token.strip())
    if any(not re.fullmatch(r'[a-z][a-z0-9-]{0,47}', token) for token in tokens):
        return frozenset()
    return tokens
