"""Phone control ops 13/14: command-kind allowlist, timeouts/expiry, approval policy.

Builds on op 12's queue (app.device_pairing):
- Op 14 allowlist: only kinds in COMMAND_ALLOWLIST can be queued. Anything touching
  messages, calls or payments ALWAYS requires explicit approval in the web UI; the
  prefix rule is enforced independently of the table so a future allowlist edit
  cannot silently un-gate a sensitive kind.
- Every entry carries "implemented": "yes" only for the seven kinds the Android
  SafeCommandExecutor actually runs (apps/android .../phonecontrol/Models.kt
  DeviceKinds.SUPPORTED). The rest stay allowlisted for forward compatibility -
  they can be queued (sensitive ones only behind approval) and the phone refuses
  them cleanly - and are marked "no" so callers can see they are not supported yet.
- Op 13 timeouts: queued commands the device never picked up and delivered commands
  it never completed become 'expired' once expires_at passes. The sweep is lazy: it
  runs inside poll/list/result/decision calls. pending_approval never expires on the
  queue timeout; approving restarts the pickup timeout.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid, utc_after, utc_now
from domain import TenantContext

router = APIRouter()

# Op 14 allowlist. "risk" is informational for the UI; the approval gate is the
# prefix rule in command_requires_approval, not this table.
COMMAND_ALLOWLIST: dict[str, dict[str, str]] = {
    "device.ping": {"risk": "low", "description": "Liveness check; device acks immediately.", "implemented": "no"},
    "device.sync": {"risk": "low", "description": "Device pushes a status/capabilities refresh.", "implemented": "no"},
    "device.locate": {"risk": "low", "description": "Device reports its current location fix.", "implemented": "no"},
    "notifications.read": {"risk": "medium", "description": "Device reads active notification bar entries.", "implemented": "no"},
    "messages.read": {"risk": "sensitive", "description": "Read recent SMS messages on the device.", "implemented": "no"},
    "messages.send": {"risk": "sensitive", "description": "Send an SMS message from the device.", "implemented": "no"},
    "calls.place": {"risk": "sensitive", "description": "Place an outgoing phone call.", "implemented": "no"},
    "calls.end": {"risk": "sensitive", "description": "End the current phone call.", "implemented": "no"},
    "payments.initiate": {"risk": "sensitive", "description": "Start a payment flow on the device.", "implemented": "no"},
    "payments.status": {"risk": "sensitive", "description": "Read status of a payment flow on the device.", "implemented": "no"},
    "device.open_app": {"risk": "low", "description": "Open an installed app by package name.", "implemented": "yes"},
    "device.notify": {"risk": "low", "description": "Show a notification on the phone.", "implemented": "yes"},
    "device.torch": {"risk": "low", "description": "Turn the flashlight on or off.", "implemented": "yes"},
    "device.vibrate": {"risk": "low", "description": "Vibrate the phone for up to 2 seconds.", "implemented": "yes"},
    "device.clipboard_set": {"risk": "low", "description": "Put up to 300 characters of text on the phone clipboard.", "implemented": "yes"},
    "device.open_url": {"risk": "low", "description": "Open an https link in the phone browser.", "implemented": "yes"},
    "device.ring": {"risk": "low", "description": "Find my phone: ring at full alarm volume for up to 20 seconds.", "implemented": "yes"},
    "device.ui_read": {"risk": "sensitive", "description": "Read the visible text of the foreground screen (accessibility service, owner confirm).", "implemented": "yes"},
    "device.ui_tap": {"risk": "sensitive", "description": "Tap the on-screen item with the given text (accessibility service, owner confirm).", "implemented": "yes"},
    "device.ui_type": {"risk": "sensitive", "description": "Type text into the focused field (accessibility service, owner confirm).", "implemented": "yes"},
    "device.ui_key": {"risk": "sensitive", "description": "Press Back, Home or Recents (accessibility service, owner confirm).", "implemented": "yes"},
    "device.ui_scroll": {"risk": "sensitive", "description": "Scroll the foreground list up or down (accessibility service, owner confirm).", "implemented": "yes"},
}

APPROVAL_PREFIXES = ("messages.", "calls.", "payments.", "device.ui_")

DEFAULT_TIMEOUT_SECONDS = 120
MAX_TIMEOUT_SECONDS = 3600


_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


MAX_VIBRATE_MS = 2000
MAX_CLIPBOARD_CHARS = 300
MAX_URL_CHARS = 2000
MAX_RING_SECONDS = 20
MAX_UI_TAP_CHARS = 100
MAX_UI_TYPE_CHARS = 500
UI_KEYS = ("back", "home", "recents")
UI_DIRECTIONS = ("up", "down")
DEFAULT_RING_SECONDS = 20


def _is_plain_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _https_url_error(url: Any) -> str | None:
    """Only absolute https URLs with a host and no credentials. javascript:, intent:, file:, http: etc. are refused."""
    msg = "payload.url must be an https:// URL"
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
        return msg
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return msg
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError:
        return msg
    if parts.scheme != "https" or not host or parts.username is not None or parts.password is not None:
        return msg
    return None


def validate_command_payload(kind: str, payload: dict[str, Any]) -> str | None:
    """Return an error message for an invalid payload of a safe phone-action kind, else None."""
    if kind == "device.open_app":
        pkg = payload.get("package")
        if not isinstance(pkg, str) or len(pkg) > 150 or not _PACKAGE_RE.match(pkg):
            return "payload.package must be an Android package name"
    elif kind == "device.notify":
        text, title = payload.get("text"), payload.get("title")
        if not isinstance(text, str) or not text.strip() or len(text) > 300:
            return "payload.text is required (max 300 characters)"
        if title is not None and (not isinstance(title, str) or len(title) > 80):
            return "payload.title must be a string of at most 80 characters"
    elif kind == "device.torch":
        if not isinstance(payload.get("on"), bool):
            return "payload.on must be true or false"
    elif kind == "device.vibrate":
        ms = payload.get("ms")
        if not _is_plain_int(ms) or not 1 <= ms <= MAX_VIBRATE_MS:
            return f"payload.ms must be an integer from 1 to {MAX_VIBRATE_MS}"
    elif kind == "device.clipboard_set":
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CLIPBOARD_CHARS:
            return f"payload.text is required (max {MAX_CLIPBOARD_CHARS} characters)"
    elif kind == "device.open_url":
        return _https_url_error(payload.get("url"))
    elif kind == "device.ring":
        seconds = payload.get("seconds", DEFAULT_RING_SECONDS)
        if not _is_plain_int(seconds) or not 1 <= seconds <= MAX_RING_SECONDS:
            return f"payload.seconds must be an integer from 1 to {MAX_RING_SECONDS}"
    elif kind == "device.ui_read":
        if payload:
            return "payload must be empty"
    elif kind == "device.ui_tap":
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_UI_TAP_CHARS:
            return f"payload.text is required (max {MAX_UI_TAP_CHARS} characters)"
    elif kind == "device.ui_type":
        text, pkg = payload.get("text"), payload.get("package")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_UI_TYPE_CHARS:
            return f"payload.text is required (max {MAX_UI_TYPE_CHARS} characters)"
        if not isinstance(pkg, str) or len(pkg) > 150 or not _PACKAGE_RE.match(pkg):
            return "payload.package must name the app being typed into"
    elif kind == "device.ui_key":
        if payload.get("key") not in UI_KEYS:
            return "payload.key must be back, home or recents"
    elif kind == "device.ui_scroll":
        if payload.get("direction") not in UI_DIRECTIONS:
            return "payload.direction must be up or down"
    return None


def command_requires_approval(kind: str) -> bool:
    """Anything touching messages, calls or payments always needs explicit approval."""
    return kind.startswith(APPROVAL_PREFIXES)


def expire_due_commands(conn: Any, tenant_id: str) -> None:
    """Lazy timeout sweep for one tenant."""
    now = utc_now()
    conn.execute(
        "UPDATE device_commands SET status = 'expired' WHERE tenant_id = ? AND status IN ('queued', 'delivered') AND expires_at < ?",
        (tenant_id, now),
    )


class CommandDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    reason: str = Field(min_length=1, max_length=2000)


@router.get("/api/v1/device-commands/allowlist", summary="List allowlisted device command kinds", tags=["Devices"])
def list_command_allowlist(request: Request, ctx: TenantContext = Depends(require_perm("device:read"))):
    items = [
        {"kind": name, "risk": meta["risk"], "description": meta["description"], "requires_approval": command_requires_approval(name), "implemented": meta["implemented"] == "yes"}
        for name, meta in sorted(COMMAND_ALLOWLIST.items())
    ]
    return ok_response(request, {"items": items})


@router.post("/api/v1/device-commands/{command_id}/decision", summary="Approve or reject an approval-gated command", tags=["Devices"])
def decide_command(request: Request, command_id: str, body: CommandDecisionRequest, ctx: TenantContext = Depends(require_perm("approval:decide"))):
    """Op 14: the explicit web-UI approval. Approving moves the command to 'queued'
    with a fresh pickup timeout so the device can fetch it; rejecting closes it."""
    command_id = require_uuid(command_id, "command_id")
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM device_commands WHERE id = ? AND tenant_id = ?", (command_id, ctx.tenant_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Command not found")
        row = dict(row)
        if row["status"] != "pending_approval":
            raise ApiError(409, "CONFLICT", f"Command is {row['status']}; only a pending_approval command can be decided")
        new_status = "queued" if body.decision == "approved" else "rejected"
        expires_at = utc_after(seconds=int(row["timeout_seconds"]), hours=0) if new_status == "queued" else row["expires_at"]
        conn.execute(
            "UPDATE device_commands SET status = ?, decision_by = ?, decision_at = ?, decision_reason = ?, expires_at = ? WHERE id = ? AND tenant_id = ?",
            (new_status, ctx.user_id, now, body.reason, expires_at, command_id, ctx.tenant_id),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action=f"device.command_{body.decision}",
            resource_type="device", resource_id=str(row["device_id"]), outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"command_id": command_id, "kind": row["kind"]},
        )
    return ok_response(request, {"id": command_id, "status": new_status})
