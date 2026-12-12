from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

_f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_f.close()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_f.name}")

from fastapi.testclient import TestClient  # noqa: E402
from app import main as api_main  # noqa: E402


def test_unhandled_exception_returns_500_and_logs_redacted(caplog):
    n_before = len(api_main.app.router.routes)

    @api_main.app.get("/__boom")
    def _boom():
        raise ValueError("db exploded password=hunter2 sk-ABCDEFGHIJKLMNOPQRSTUVWX")

    client = TestClient(api_main.app, raise_server_exceptions=False)
    with caplog.at_level(logging.INFO, logger="a30.platform"):
        # a30.platform has its own handler and may not propagate; capture directly too
        lines: list[str] = []
        h = logging.Handler()
        h.emit = lambda rec: lines.append(rec.getMessage())  # type: ignore[assignment]
        lg = logging.getLogger("a30.platform")
        lg.addHandler(h)
        try:
            r = client.get("/__boom", headers={"X-Request-ID": "req-123"})
        finally:
            lg.removeHandler(h)
            del api_main.app.router.routes[n_before:]
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    rec = next(json.loads(l) for l in lines if "http.unhandled_exception" in l)
    assert rec["request_id"] == "req-123" and rec["path"] == "/__boom" and rec["error_type"] == "ValueError"
    assert "sk-ABCDEFGHIJKLMNOPQRSTUVWX" not in json.dumps(rec)
    assert rec["where"].startswith("test_unhandled_500_logged.py:")
