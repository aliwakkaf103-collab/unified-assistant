from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR / "apps/api") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "apps/api"))

from app.config import Settings, validate_security_config  # noqa: E402


def _clean(monkeypatch):
    for k in ("APP_ENV", "COOKIE_SAMESITE", "COOKIE_SECURE", "APP_SECRET_KEY", "CORS_ALLOWED_ORIGINS", "DATABASE_URL"):
        monkeypatch.delenv(k, raising=False)


def test_default_is_valid(monkeypatch):
    _clean(monkeypatch)
    validate_security_config(Settings())


@pytest.mark.parametrize("v", ["lax", "Strict", "NONE", " lax "])
def test_valid_values(monkeypatch, v):
    _clean(monkeypatch)
    monkeypatch.setenv("COOKIE_SAMESITE", v)
    validate_security_config(Settings())


@pytest.mark.parametrize("v", ["", "relaxed", "true"])
def test_invalid_value_fails_startup(monkeypatch, v):
    _clean(monkeypatch)
    monkeypatch.setenv("COOKIE_SAMESITE", v)
    with pytest.raises(RuntimeError, match="COOKIE_SAMESITE"):
        validate_security_config(Settings())


def test_none_with_insecure_cookie_in_production_fails(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("COOKIE_SAMESITE", "none")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="Secure"):
        validate_security_config(Settings())
