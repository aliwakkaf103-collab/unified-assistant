"""P11: import memory items from Markdown, bounded and noise-filtered.

Bullets under headings become candidate memory items (status 'candidate', so
nothing reaches the chat context before the normal approval step). Noise -
empty lines, code fences, images, bare links, tiny fragments - is dropped, and
the call is capped in both input size and item count.
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import TenantContext, require_chat_user_scope
from app.helpers import record_audit_event
from policies import contains_secret

MAX_MARKDOWN_CHARS = 10_000
MAX_ITEMS = 50
MAX_CONTENT_CHARS = 500
MIN_CONTENT_CHARS = 8

_HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_LINK_ONLY_RE = re.compile(r"^\[?https?://")
_IMAGE_RE = re.compile(r"^!\[")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_TAG_RE = re.compile(r"[*_`#]+")


def parse_markdown_items(markdown: str, stats: dict[str, int] | None = None) -> list[dict[str, str]]:
    """Extract candidate {subject, content} pairs from markdown. Pure and bounded.
    When stats is given, counts dropped secret-looking bullets under stats["secrets"]."""
    text = markdown[:MAX_MARKDOWN_CHARS]
    items: list[dict[str, str]] = []
    heading = ""
    in_code = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line:
            continue
        h = _HEADING_RE.match(line)
        if h:
            heading = h.group(1).strip()[:120]
            continue
        b = _BULLET_RE.match(line)
        if not b:
            continue
        content = b.group(1).strip()
        if _IMAGE_RE.match(content) or _LINK_ONLY_RE.match(content):
            continue
        # Check the RAW bullet for secrets here: the markdown tag-stripping below
        # would mangle token shapes (it eats underscores) before any later filter.
        if contains_secret(content):
            if stats is not None:
                stats["secrets"] = stats.get("secrets", 0) + 1
            continue
        content = _MD_LINK_RE.sub(lambda m: m.group(1), content).strip()
        content = _TAG_RE.sub("", content).strip()
        if len(content) < MIN_CONTENT_CHARS:
            continue
        if content.upper() == content and len(content) < 30:
            continue  # shouty boilerplate
        subject = heading or (content[:60].rsplit(" ", 1)[0] if len(content) > 60 else content)
        items.append({"subject": subject[:200], "content": content[:MAX_CONTENT_CHARS]})
        if len(items) >= MAX_ITEMS:
            break
    return items


class MemoryImportRequest(BaseModel):
    markdown: str = Field(min_length=1, max_length=MAX_MARKDOWN_CHARS)


def register_memory_import(app: FastAPI, *, require_perm, ok_response) -> None:
    @app.post("/api/v1/memory/import", status_code=201, summary="Import memory items from Markdown (bounded, noise-filtered)", tags=["Memory"], dependencies=[Depends(require_chat_user_scope("memory_own"))])
    def import_memory_markdown(
        request: Request,
        body: MemoryImportRequest,
        ctx: TenantContext = Depends(require_perm("memory:write")),
    ):
        stats: dict[str, int] = {}
        items = parse_markdown_items(body.markdown, stats)
        # Same guardrail as create_memory_item and chat auto-extraction: imported
        # bullets that look like secrets are dropped, not stored. parse_markdown_items
        # already drops them on the raw text; this counts them for the caller and
        # catches anything that survives parsing.
        kept = [i for i in items if not contains_secret(i["content"]) and not contains_secret(i["subject"])]
        skipped_secrets = stats.get("secrets", 0) + (len(items) - len(kept))
        items = kept
        now = utc_now()
        ids: list[str] = []
        with db_session(tenant_id=ctx.tenant_id) as conn:
            for item in items:
                mid = uuid.uuid4().hex
                conn.execute(
                    "INSERT INTO memory_items (id, tenant_id, project_id, subject, memory_type, status, content, sensitivity, confidence, source, provenance, owner_user_id, category, created_at, updated_at) "
                    "VALUES (?, ?, NULL, ?, 'semantic', 'candidate', ?, 'internal', 0.6, 'markdown_import', '{}', ?, 'fact', ?, ?)",
                    (mid, ctx.tenant_id, item["subject"], item["content"], ctx.user_id, now, now),
                )
                ids.append(mid)
            if ids:
                record_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_type="user",
                    actor_id=ctx.user_id,
                    action="memory.imported",
                    resource_type="memory",
                    resource_id=None,
                    outcome="success",
                    correlation_id=ctx.correlation_id,
                    trace_id=ctx.trace_id,
                )
        return ok_response(request, {"imported": len(ids), "ids": ids, "skipped_secrets": skipped_secrets}, status_code=201)
