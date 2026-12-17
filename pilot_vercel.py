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
# Only this isolated pilot entrypoint installs the unavailable-action boundary.
os.environ["A30_REX_PRIVATE_CHAT_ONLY"] = "1"

from app.main import app  # noqa: E402  real FastAPI instance (Vercel detection)
from pilot_ingress import PilotIngress  # noqa: E402
from pilot_web_scope import PilotWebScope  # noqa: E402

app.add_middleware(PilotWebScope)
app.add_middleware(
    PilotIngress,
    owner=os.getenv("A30_PILOT_TELEGRAM_OWNER_ID", ""),
    secret=os.getenv("TELEGRAM_WEBHOOK_SECRET", ""),
)
