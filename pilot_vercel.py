"""Vercel serverless entrypoint for the isolated Rex pilot (source-only, no secrets).

Same application as the Docker pilot: a real FastAPI instance for Vercel detection,
with the fail-closed Telegram gate as ASGI middleware. Telegram stays closed until
TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET, A30_PILOT_TELEGRAM_OWNER_ID and
A30_PILOT_TELEGRAM_TENANT_SLUG are all set deliberately.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for sub in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies",
            "packages/providers", "packages/persona", "packages/helpers", "packages/jobs", "packages/voice", ""):
    sys.path.insert(0, str(ROOT / sub)) if sub else sys.path.insert(0, str(ROOT))

os.environ.setdefault("UNIFIED_WEB_DIST", str(ROOT / "apps" / "web" / "dist"))
from pilot_ingress import create_app  # noqa: E402

app = create_app()
