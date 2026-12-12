"""G07 spike: read-only Google Calendar fetch over the existing OAuth vault.

See 03_Archive/A30_AI_Executive/docs-history/CALENDAR_READONLY_SPIKE.md (repo root). Read-only by design: this module never
writes to Google. Every public function degrades to an empty result with a
logged reason instead of raising, so callers (chat grounding, dashboards) can
treat "no calendar" and "calendar failed" the same way.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.parse
import urllib.request
from typing import Any

from app.helpers import utc_after, utc_now

logger = logging.getLogger("a30.calendar")

CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
CALENDAR_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"


def calendar_connection_token(conn: Any) -> str | None:
    """Access token of a live google connection holding the calendar.readonly scope.

    Reuses the same refresh path as the Gmail connection when the access token
    is expired and a refresh token exists.
    """
    from app.helpers import is_past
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
            ("%calendar.readonly%",),
        ).fetchone()
    except Exception:
        logger.exception("calendar token lookup failed")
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
        logger.error("calendar access token expired and no refresh token stored")
        return None
    try:
        return decrypt_secret(row["access_token_enc"])
    except Exception:
        logger.warning("calendar token could not be decrypted")
        return None


def list_upcoming_events(conn: Any, *, hours_ahead: int = 24, max_results: int = 10) -> list[dict[str, Any]]:
    """Primary-calendar events for the next `hours_ahead` hours, normalized.

    Returns [] (never raises) when no connection exists or the API call fails.
    """
    token = calendar_connection_token(conn)
    if not token:
        return []
    query = urllib.parse.urlencode(
        {
            "timeMin": utc_now(),
            "timeMax": utc_after(hours=hours_ahead),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": str(max_results),
        }
    )
    req = urllib.request.Request(
        f"{CALENDAR_EVENTS_URL}?{query}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed Google host  # nosec B310 - fixed https host constant, no user-supplied scheme or host
            payload = json.loads(resp.read().decode())
    except Exception:
        logger.exception("calendar events fetch failed")
        return []
    events = []
    for item in payload.get("items", [])[:max_results]:
        start = item.get("start") or {}
        end = item.get("end") or {}
        events.append(
            {
                "id": item.get("id", ""),
                "summary": item.get("summary", "(no title)"),
                "start": start.get("dateTime") or start.get("date") or "",
                "end": end.get("dateTime") or end.get("date") or "",
                "location": item.get("location", ""),
            }
        )
    return events
