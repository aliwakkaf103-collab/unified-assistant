"""Contact book routes: /api/v1/contacts CRUD.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
and their private helpers unchanged; deps come from the shared modules, not
from main.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, get_current_context
from app.envelope import ok_response
from app.helpers import iso_ts, require_uuid, utc_now
from contracts import ContactCreateRequest, ContactUpdateRequest


def register_contacts(app) -> None:
    app.get("/api/v1/contacts", summary="List the caller's contacts", tags=["Contacts"])(_list_contacts)
    app.post("/api/v1/contacts", status_code=201, summary="Add a contact", tags=["Contacts"])(_create_contact)
    app.patch("/api/v1/contacts/{contact_id}", summary="Update a contact", tags=["Contacts"])(_update_contact)
    app.delete("/api/v1/contacts/{contact_id}", summary="Delete a contact", tags=["Contacts"])(_delete_contact)


def _contact_row(r: Any) -> dict:
    return {"id": r["id"], "name": r["name"], "email": r["email"], "phone": r["phone"], "notes": r["notes"], "created_at": r["created_at"], "updated_at": r["updated_at"]}


_CONTACT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean_contact_email(value: str | None) -> str | None:
    """Trim an optional contact email; blank becomes None; malformed raises 400."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if not _CONTACT_EMAIL_RE.match(value):
        raise ApiError(400, "VALIDATION_ERROR", "Invalid email")
    return value


def _list_contacts(request: Request, q: str | None = None, limit: int = Query(default=500, ge=1, le=500), ctx: TenantContext = Depends(get_current_context)):
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        if q:
            escaped = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = "%" + escaped + "%"
            rows = conn.execute(
                "SELECT * FROM contacts WHERE user_id = ? AND (lower(name) LIKE ? ESCAPE '\\' OR lower(coalesce(email,'')) LIKE ? ESCAPE '\\') ORDER BY lower(name) LIMIT ?",
                (ctx.user_id, like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM contacts WHERE user_id = ? ORDER BY lower(name) LIMIT ?", (ctx.user_id, limit)).fetchall()
    return ok_response(request, {"items": [_contact_row(r) for r in rows], "next_cursor": None})


def _create_contact(request: Request, body: ContactCreateRequest, ctx: TenantContext = Depends(get_current_context)):
    if not body.name.strip():
        raise ApiError(400, "VALIDATION_ERROR", "Name must not be blank")
    body.email = _clean_contact_email(body.email)
    contact_id = str(uuid4())
    now = utc_now()
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        conn.execute(
            "INSERT INTO contacts (id, user_id, name, email, phone, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (contact_id, ctx.user_id, body.name.strip(), body.email, body.phone, body.notes, now, now),
        )
    return ok_response(request, {"id": contact_id, "name": body.name.strip(), "email": body.email, "phone": body.phone, "notes": body.notes, "created_at": now, "updated_at": now}, status_code=201)


def _update_contact(request: Request, contact_id: str, body: ContactUpdateRequest, ctx: TenantContext = Depends(get_current_context)):
    contact_id = require_uuid(contact_id, "contact_id")
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        row = conn.execute("SELECT * FROM contacts WHERE id = ? AND user_id = ?", (contact_id, ctx.user_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Contact not found")
        name = body.name.strip() if body.name is not None else row["name"]
        if not name:
            raise ApiError(400, "VALIDATION_ERROR", "Name must not be blank")
        email = _clean_contact_email(body.email) if body.email is not None else row["email"]
        phone = body.phone if body.phone is not None else row["phone"]
        notes = body.notes if body.notes is not None else row["notes"]
        now = utc_now()
        conn.execute("UPDATE contacts SET name = ?, email = ?, phone = ?, notes = ?, updated_at = ? WHERE id = ?", (name, email, phone, notes, now, contact_id))
        created_at = iso_ts(row["created_at"])
    return ok_response(request, {"id": contact_id, "name": name, "email": email, "phone": phone, "notes": notes, "created_at": created_at, "updated_at": now})


def _delete_contact(request: Request, contact_id: str, ctx: TenantContext = Depends(get_current_context)):
    contact_id = require_uuid(contact_id, "contact_id")
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        row = conn.execute("SELECT id FROM contacts WHERE id = ? AND user_id = ?", (contact_id, ctx.user_id)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Contact not found")
        conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
    return ok_response(request, {"deleted": True, "id": contact_id})


