"""notifications.payload is jsonb on Postgres: LIKE on it needs a CAST. SQLite hides this, so guard the SQL text."""
import inspect

from app.services import budget_warnings


def test_budget_warning_dedupe_casts_payload_for_postgres():
    src = inspect.getsource(budget_warnings.check_tenant_budget)
    assert "CAST(payload AS TEXT) LIKE" in src
    assert "AND payload LIKE" not in src
