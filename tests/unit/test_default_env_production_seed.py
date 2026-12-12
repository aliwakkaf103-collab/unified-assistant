"""Safe defaults: a process with no APP_ENV is production and never seeds demo accounts."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATHS = ":".join(str(ROOT / p) for p in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"))


def _run(code: str, extra_env: dict[str, str] | None = None) -> str:
    env = {k: v for k, v in os.environ.items() if k not in {"APP_ENV", "DATABASE_URL"}}
    env["PYTHONPATH"] = PATHS
    env.update(extra_env or {})
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=str(ROOT), timeout=60)
    assert out.returncode == 0, out.stderr[-800:]
    return out.stdout.strip()


def test_default_app_env_is_production():
    assert _run("from app.config import settings; print(settings.app_env)") == "production"


def _tenant_count(app_env: str | None) -> str:
    with tempfile.TemporaryDirectory() as d:
        url = f"sqlite:///{d}/t.db"
        extra = {"DATABASE_URL": url}
        if app_env:
            extra["APP_ENV"] = app_env
        code = (
            "from app import db\n"
            f"db.init_db({url!r})\n"
            f"with db.db_session({url!r}) as c:\n"
            "    print(c.execute('SELECT COUNT(*) AS n FROM tenants').fetchone()['n'])\n"
        )
        return _run(code, extra)


def test_no_demo_accounts_without_explicit_dev_or_test_env():
    # With no APP_ENV (production) SQLite is refused, so the seed code is never reached.
    for env in (None, "production"):
        try:
            _tenant_count(env)
        except AssertionError as exc:
            assert "SQLite is forbidden in production" in str(exc)
        else:
            raise AssertionError("production default must not open a SQLite database")


def test_demo_accounts_only_when_env_is_development_or_test():
    assert _tenant_count("development") != "0"
    assert _tenant_count("test") != "0"
