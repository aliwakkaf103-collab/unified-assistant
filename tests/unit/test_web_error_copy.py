from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_no_raw_error_message_reaches_ui_setters():
    for p in SRC.rglob("*.tsx"):
        s = p.read_text()
        assert "err instanceof Error ? err.message" not in s, p
        assert "String(err)" not in s, p


def test_client_has_network_and_status_fallbacks():
    c = (SRC / "api/client.ts").read_text()
    for needle in ("NETWORK_ERROR", "safeFetch", "export function friendlyError"):
        assert needle in c
    # W14: the status fallback table moved to api/errorCopy.ts.
    table = (SRC / "api/errorCopy.ts").read_text()
    assert "ERROR_COPY_BY_STATUS" in table and "errorCopyFor" in c
