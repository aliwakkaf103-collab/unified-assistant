"""P17: GET /api/v1/support-contact — support email/WhatsApp for the Help & Support screen.

the owner's rule (2026-12-05): his email and phone must NOT be hardcoded in the source
(the repo is public). The values live in the SUPPORT_EMAIL and SUPPORT_WHATSAPP
environment variables (set on Render) and are served to any signed-in user
(the privacy page sends every user to the in-app Help and Support screen); anonymous callers get 401. A variable that is not set comes back as null and the web app
hides that row instead of showing a stale or invented contact.
"""
from __future__ import annotations

import os

from fastapi import Depends, FastAPI, Request

from app.deps import TenantContext, get_current_context
from app.envelope import ok_response


def register_support_contact(app: FastAPI) -> None:
    @app.get(
        "/api/v1/support-contact",
        summary="Support email/WhatsApp from env vars, signed-in users",
        tags=["Support"],
    )
    async def support_contact(request: Request, ctx: TenantContext = Depends(get_current_context)) -> object:
        return ok_response(
            request,
            {
                "email": os.environ.get("SUPPORT_EMAIL") or None,
                "whatsapp": os.environ.get("SUPPORT_WHATSAPP") or None,
            },
        )
