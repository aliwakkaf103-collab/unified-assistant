"""Per-module environment isolation for the unit suite.

Most test files set os.environ (DATABASE_URL, A30_LOCKDOWN, ...) at import time. Pytest imports
every file during collection, so in one process the LAST imported file's values win for all of
them and any leaked change (a test that sets a flag and never restores it) hits later files.
That made the full run order dependent, while each file passed alone.

Fix without touching the tests: record the environment changes each module makes while it is
imported, then apply exactly that set when the module's tests start and put the original
environment back when they finish.
"""
from __future__ import annotations

import os

import pytest

_BASELINE: dict[str, str] = {}
_MODULE_ENV: dict[str, dict[str, str | None]] = {}


def _diff(before: dict[str, str], after: dict[str, str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for k, v in after.items():
        if before.get(k) != v:
            out[k] = v
    for k in before:
        if k not in after:
            out[k] = None
    return out


@pytest.hookimpl(hookwrapper=True)
def pytest_make_collect_report(collector):
    if not isinstance(collector, pytest.Module):
        yield
        return
    if not _BASELINE:
        _BASELINE.update(os.environ)
    before = dict(os.environ)
    outcome = yield
    _MODULE_ENV[str(collector.path)] = _diff(before, dict(os.environ))
    # Keep collection itself neutral: the next module starts from the same baseline.
    os.environ.clear()
    os.environ.update(before)


def _apply(env: dict[str, str | None]) -> None:
    for k, v in env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture(autouse=True, scope="module")
def _module_environment(request):
    saved = dict(os.environ)
    _apply(_MODULE_ENV.get(str(request.path), {}))
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


@pytest.fixture(autouse=True)
def _reset_login_email_limiter():
    """S01: the per-email login throttle is process-global; tests that log in as the same
    owner many times in one process must not trip it (the S01 tests reset it themselves)."""
    try:
        from app.rate_limit import login_email_limiter

        login_email_limiter.reset()
    except Exception:
        pass
    yield
