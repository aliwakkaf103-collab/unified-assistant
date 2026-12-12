"""G10: inbound-safe mail summary (read-only).

Lists metadata-only summaries of recent inbox messages through the owner's
Gmail connection when it carries the gmail.readonly scope. "Inbound-safe"
means: headers only (From/Subject/Date), never message bodies, never any
write, and every failure mode degrades to an empty list with a logged reason
so callers can treat "no connection" and "fetch failed" identically.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from typing import Any

from app.helpers import is_past

logger = logging.getLogger("a30.mail.inbound")

GMAIL_LIST_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
_METADATA_HEADERS = ["From", "Subject", "Date"]


def _inbound_connection_token(conn: Any) -> str | None:
    """Access token of a live google connection holding gmail.readonly."""
    from app.services.crypto_vault import decrypt_secret
    from app.services.transactional_mail import _refresh_gmail_token

    try:
        row = conn.execute(
            """
            SELECT ot.id, ot.access_token_enc, ot.refresh_token_enc, ot.expires_at
            FROM oauth_tokens ot
            WHERE ot.provider = 'google' AND ot.revoked_at IS NULL AND CAST(ot.scopes AS TEXT) LIKE ?
            ORDER BY ot.created_at DESC LIMIT 1
            """,
            ("%gmail.readonly%",),
        ).fetchone()
    except Exception:
        logger.exception("inbound mail token lookup failed")
        return None
    if not row:
        return None
    try:
        expires_at = row["expires_at"] if "expires_at" in row.keys() else None
    except Exception:
        expires_at = None
    if expires_at and is_past(expires_at):
        if row["refresh_token_enc"]:
            return _refresh_gmail_token(conn, row)
        return None
    try:
        return decrypt_secret(row["access_token_enc"])
    except Exception:
        return None


def _get_json(token: str, url: str) -> dict[str, Any] | None:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed Google host  # nosec B310 - fixed https host constant, no user-supplied scheme or host
            return json.loads(resp.read().decode())
    except Exception:
        logger.exception("gmail api get failed: %s", url.split("?")[0])
        return None


def list_recent_subjects(conn: Any, *, max_results: int = 10) -> list[dict[str, str]]:
    """Metadata-only summaries of the newest inbox messages. Never raises.

    Each item: {id, from, subject, date}. Bodies are never fetched.
    """
    token = _inbound_connection_token(conn)
    if not token:
        return []
    query = urllib.parse.urlencode(
        {
            "maxResults": str(max_results),
            "labelIds": "INBOX",
        }
    )
    listing = _get_json(token, f"{GMAIL_LIST_URL}?{query}")
    if not listing:
        return []
    summaries: list[dict[str, str]] = []
    for stub in listing.get("messages", [])[:max_results]:
        meta_params = urllib.parse.urlencode(
            {"format": "metadata", "metadataHeaders": _METADATA_HEADERS}, doseq=True
        )
        meta = _get_json(token, f"{GMAIL_LIST_URL}/{stub.get('id', '')}?{meta_params}")
        if not meta:
            continue
        headers = {h.get("name", ""): h.get("value", "") for h in (meta.get("payload") or {}).get("headers", [])}
        summaries.append(
            {
                "id": stub.get("id", ""),
                "from": headers.get("From", ""),
                "subject": headers.get("Subject", "(no subject)"),
                "date": headers.get("Date", ""),
            }
        )
    return summaries
