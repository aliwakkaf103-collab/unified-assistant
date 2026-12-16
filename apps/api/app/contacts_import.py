"""P21: bounded CSV import of contacts. Kept out of main.py on purpose.

POST /api/v1/contacts/import  {csv_text, dry_run}
Header row required. Recognised columns (case-insensitive): name, email, phone, notes.
Bounds: 200 KB of text, 200 data rows per call, 2000 contacts per user in total.
Rows with a blank name, a malformed email or an over-long field are rejected with a reason and a row number;
rows whose email already exists for this user (or earlier in the same file) are skipped, never overwritten.
Contacts are per-user: the import only ever touches the caller's own rows.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Request

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, get_current_context
from app.envelope import ok_response
from contracts import ContactsImportRequest

MAX_ROWS = 200
MAX_CONTACTS_PER_USER = 2000
LIMITS = {"name": 200, "email": 320, "phone": 40, "notes": 2000}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ALIASES = {"name": "name", "full name": "name", "full_name": "name", "email": "email", "e-mail": "email", "email address": "email", "phone": "phone", "mobile": "phone", "tel": "phone", "notes": "notes", "note": "notes"}


def _neutralise(value: str) -> str:
    """Stop a spreadsheet from running a cell the user later exports: prefix a quote to leading = or @."""
    return "'" + value if value[:1] in ("=", "@") else value


def parse_rows(csv_text: str) -> list[dict[str, str]]:
    text = csv_text.lstrip("\ufeff")
    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        header = next(reader)
    except StopIteration:
        raise ApiError(400, "VALIDATION_ERROR", "The file is empty")
    cols: dict[int, str] = {}
    for i, h in enumerate(header):
        key = _ALIASES.get(h.strip().lower())
        if key and key not in cols.values():
            cols[i] = key
    if "name" not in cols.values():
        raise ApiError(400, "VALIDATION_ERROR", "The first row must be a header with a name column")
    rows: list[dict[str, str]] = []
    for raw in reader:
        if not any(c.strip() for c in raw):
            continue
        if len(rows) >= MAX_ROWS:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", f"At most {MAX_ROWS} rows per import")
        rows.append({k: (raw[i].strip() if i < len(raw) else "") for i, k in cols.items()})
    return rows


def validate_row(row: dict[str, str]) -> tuple[dict[str, str | None] | None, str | None]:
    name = row.get("name", "").strip()
    if not name:
        return None, "blank_name"
    email = row.get("email", "").strip()
    if email and not _EMAIL_RE.match(email):
        return None, "invalid_email"
    out: dict[str, str | None] = {"name": _neutralise(name), "email": email or None, "phone": row.get("phone", "").strip() or None, "notes": _neutralise(row.get("notes", "").strip()) or None}
    for k, limit in LIMITS.items():
        if out[k] is not None and len(str(out[k])) > limit:
            return None, f"{k}_too_long"
    return out, None


def import_contacts(request: Request, body: ContactsImportRequest, ctx: TenantContext = Depends(get_current_context)):
    rows = parse_rows(body.csv_text)
    if not rows:
        raise ApiError(400, "VALIDATION_ERROR", "No data rows found under the header")
    now = utc_now()
    created: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    skipped = 0
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        existing = conn.execute("SELECT lower(coalesce(email, '')) AS e FROM contacts WHERE user_id = ?", (ctx.user_id,)).fetchall()
        seen = {str(r["e"]) for r in existing if str(r["e"])}
        total = len(existing)
        for n, row in enumerate(rows, start=2):  # row 1 is the header
            clean, reason = validate_row(row)
            if clean is None:
                rejected.append({"row": n, "reason": reason})
                continue
            key = str(clean["email"] or "").lower()
            if key and key in seen:
                skipped += 1
                continue
            if total + len(created) >= MAX_CONTACTS_PER_USER:
                rejected.append({"row": n, "reason": "contact_limit"})
                continue
            if key:
                seen.add(key)
            cid = str(uuid4())
            created.append({"id": cid, **clean})
            if not body.dry_run:
                conn.execute(
                    "INSERT INTO contacts (id, user_id, name, email, phone, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (cid, ctx.user_id, clean["name"], clean["email"], clean["phone"], clean["notes"], now, now),
                )
    return ok_response(
        request,
        {"dry_run": body.dry_run, "total_rows": len(rows), "created": len(created), "skipped_duplicates": skipped, "rejected": rejected[:50], "rejected_count": len(rejected)},
        status_code=200,
    )


def register_contacts_import(app: FastAPI) -> None:
    app.post("/api/v1/contacts/import", summary="Import contacts from CSV text (bounded)", tags=["Contacts"])(import_contacts)
