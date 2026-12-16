"""Wave 7 user preferences: W29 server-persisted language/theme, P14 persona tone.

The web app kept language and theme in localStorage only, so they reset per
device. This module stores them per user (per tenant) in user_settings
(migration 0034) so they follow the account. Keys and value ranges are fixed
and validated here; unknown keys are rejected so the table stays clean.
P14's persona tone slider is stored as an integer 0-100; it only tunes the
assistant's tone - the Levantine/MSA persona copy itself is untouched.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, utc_now

# key -> allowed values (None means integer 0-100)
ALLOWED: dict[str, frozenset[str] | None] = {
    "pref_lang": frozenset({"ar", "en"}),
    "pref_theme": frozenset({"day", "night"}),
    "persona_tone": None,
}


class UserPreferencePut(BaseModel):
    key: str = Field(min_length=1, max_length=50)
    value: str = Field(min_length=1, max_length=100)


def _validate(key: str, value: str) -> None:
    if key not in ALLOWED:
        raise ApiError(400, "VALIDATION_ERROR", f"Unknown preference key: {key}")
    allowed = ALLOWED[key]
    if allowed is not None:
        if value not in allowed:
            raise ApiError(400, "VALIDATION_ERROR", f"Invalid value for {key}: {value}")
        return
    try:
        n = int(value)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", f"Invalid value for {key}: {value}") from None
    if not 0 <= n <= 100:
        raise ApiError(400, "VALIDATION_ERROR", f"Invalid value for {key}: must be 0-100")


def register_user_prefs(app: FastAPI) -> None:
    @app.get("/api/v1/users/me/preferences", summary="My server-persisted preferences (W29/P14)", tags=["Users"])
    def get_preferences(request: Request, ctx: TenantContext = Depends(require_perm("notification:read"))):
        with db_session(tenant_id=ctx.tenant_id) as conn:
            rows = conn.execute(
                "SELECT key, value FROM user_settings WHERE tenant_id = ? AND user_id = ?",
                (ctx.tenant_id, ctx.user_id),
            ).fetchall()
        prefs = {str(r["key"]): str(r["value"]) for r in rows}
        return ok_response(request, {
            "pref_lang": prefs.get("pref_lang"),
            "pref_theme": prefs.get("pref_theme"),
            "persona_tone": int(prefs["persona_tone"]) if prefs.get("persona_tone") is not None else None,
        })

    @app.put("/api/v1/users/me/preferences", summary="Set one preference (W29/P14)", tags=["Users"])
    def put_preference(request: Request, payload: UserPreferencePut, ctx: TenantContext = Depends(require_perm("notification:write"))):
        _validate(payload.key, payload.value)
        now = utc_now()
        with db_session(tenant_id=ctx.tenant_id) as conn:
            conn.execute(
                """INSERT INTO user_settings (user_id, tenant_id, key, value, updated_at) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
                (ctx.user_id, ctx.tenant_id, payload.key, payload.value, now),
            )
            record_audit_event(
                conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="user_setting.updated",
                resource_type="user", resource_id=ctx.user_id, outcome="success",
                correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"key": payload.key},
            )
        return ok_response(request, {"key": payload.key, "value": payload.value, "updated_at": now})
