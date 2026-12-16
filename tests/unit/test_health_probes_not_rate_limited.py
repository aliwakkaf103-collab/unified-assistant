"""Orchestrator probes (/api/v1/livez, /api/v1/readyz) must never be 429'd."""
from __future__ import annotations

import dataclasses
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


def test_probes_skip_api_rate_limit_in_production(monkeypatch):
    monkeypatch.setattr(api_main, "settings", dataclasses.replace(api_main.settings, app_env="production"))
    monkeypatch.setattr(api_main.api_rate_limiter, "allow", lambda key, **kw: (False, 5))
    client = TestClient(api_main.app)
    for path in ("/api/v1/livez", "/api/v1/health/live", "/api/v1/readyz", "/api/v1/health/ready"):
        assert client.get(path).status_code != 429, path
    assert client.get("/api/v1/public/status").status_code == 429
