"""Suite-wide isolation for process-global rate limiters.

The API keeps its rate limiters in module globals. Under pytest every test module shares one
process (and one TestClient IP), so a few modules logging in many times could push a later,
unrelated test into a 429. test_soc_defensive_p8 failed that way depending on module order.
Reset all limiters before every test; tests that exercise limits set up their own state.
"""
from __future__ import annotations

import os

import pytest

# The API defaults APP_ENV to production (no seeded demo accounts). Tests run as APP_ENV=test unless a test sets it.
os.environ.setdefault("APP_ENV", "test")


@pytest.fixture(autouse=True)
def _reset_global_rate_limiters():
    try:
        from app import rate_limit

        for name in ("api_rate_limiter", "auth_rate_limiter", "login_email_limiter"):
            lim = getattr(rate_limit, name, None)
            if lim is not None:
                lim.reset()
    except Exception:
        pass
    yield
