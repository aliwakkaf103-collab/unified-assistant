"""P20: contact tags plus tag/text search. Kept out of main.py on purpose.

GET /api/v1/contacts/search   ?q= (name, email, phone, notes, tag text) &tag= (exact tag) &limit=
GET /api/v1/contacts/tags     the caller's tags with counts
PUT /api/v1/contacts/{id}/tags  replace a contact's tag set
Everything is scoped to the caller (contacts are per-user); another user's contact id is a 404.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, get_current_context
from app.envelope import ok_response
from app.helpers import require_uuid
from app.tag_utils import like_pattern, normalize_tag, normalize_tags


class ContactTagsBody(BaseModel):
    tags: list[str] = Field(max_length=50)


def _tags_for(conn: Any, user_id: str, contact_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {cid: [] for cid in contact_ids}
    if not contact_ids:
        return out
    marks = ",".join("?" for _ in contact_ids)
    rows = conn.execute(
        f"SELECT contact_id, tag FROM contact_tags WHERE user_id = ? AND contact_id IN ({marks}) ORDER BY tag",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        (user_id, *contact_ids),
    ).fetchall()
    for r in rows:
        out.setdefault(str(r["contact_id"]), []).append(str(r["tag"]))
    return out


def search_contacts(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    tag: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
    ctx: TenantContext = Depends(get_current_context),
):
    where = ["c.user_id = ?"]
    params: list[Any] = [ctx.user_id]
    if tag and tag.strip():
        where.append("EXISTS (SELECT 1 FROM contact_tags ft WHERE ft.contact_id = c.id AND ft.user_id = ? AND ft.tag = ?)")
        params += [ctx.user_id, normalize_tag(tag)]
    if q and q.strip():
        like = like_pattern(q)
        where.append(
            "(lower(c.name) LIKE ? ESCAPE '\\' OR lower(coalesce(c.email,'')) LIKE ? ESCAPE '\\' "
            "OR lower(coalesce(c.phone,'')) LIKE ? ESCAPE '\\' OR lower(coalesce(c.notes,'')) LIKE ? ESCAPE '\\' "
            "OR EXISTS (SELECT 1 FROM contact_tags qt WHERE qt.contact_id = c.id AND qt.user_id = ? AND qt.tag LIKE ? ESCAPE '\\'))"
        )
        params += [like, like, like, like, ctx.user_id, like]
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        rows = conn.execute(f"SELECT c.* FROM contacts c WHERE {' AND '.join(where)} ORDER BY lower(c.name), c.id LIMIT ?", (*params, limit)).fetchall()  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        ids = [str(r["id"]) for r in rows]
        tags = _tags_for(conn, ctx.user_id, ids)
    items = [
        {"id": str(r["id"]), "name": r["name"], "email": r["email"], "phone": r["phone"], "notes": r["notes"], "tags": tags.get(str(r["id"]), []), "created_at": r["created_at"], "updated_at": r["updated_at"]}
        for r in rows
    ]
    return ok_response(request, {"items": items, "next_cursor": None})


def list_contact_tags(request: Request, ctx: TenantContext = Depends(get_current_context)):
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        rows = conn.execute(
            "SELECT t.tag AS tag, COUNT(*) AS n FROM contact_tags t JOIN contacts c ON c.id = t.contact_id AND c.user_id = t.user_id "
            "WHERE t.user_id = ? GROUP BY t.tag ORDER BY COUNT(*) DESC, t.tag",
            (ctx.user_id,),
        ).fetchall()
    return ok_response(request, {"items": [{"tag": str(r["tag"]), "count": int(r["n"])} for r in rows]})


def set_contact_tags(request: Request, contact_id: str, body: ContactTagsBody, ctx: TenantContext = Depends(get_current_context)):
    contact_id = require_uuid(contact_id, "contact_id")
    tags = normalize_tags(body.tags)
    now = utc_now()
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        if not conn.execute("SELECT id FROM contacts WHERE id = ? AND user_id = ?", (contact_id, ctx.user_id)).fetchone():
            raise ApiError(404, "NOT_FOUND", "Contact not found")
        conn.execute("DELETE FROM contact_tags WHERE contact_id = ? AND user_id = ?", (contact_id, ctx.user_id))
        for t in tags:
            conn.execute("INSERT INTO contact_tags (contact_id, user_id, tag, created_at) VALUES (?, ?, ?, ?)", (contact_id, ctx.user_id, t, now))
    return ok_response(request, {"id": contact_id, "tags": sorted(tags)})


def register_contact_tags(app: FastAPI) -> None:
    app.get("/api/v1/contacts/search", summary="Search the caller's contacts by text and tag", tags=["Contacts"])(search_contacts)
    app.get("/api/v1/contacts/tags", summary="List the caller's contact tags with counts", tags=["Contacts"])(list_contact_tags)
    app.put("/api/v1/contacts/{contact_id}/tags", summary="Replace a contact's tags", tags=["Contacts"])(set_contact_tags)
