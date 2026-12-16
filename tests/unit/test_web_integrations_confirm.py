from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_integrations_use_in_app_confirm_dialog():
    """Revoke/disconnect used window.confirm: it blocks the tab, ignores the
    app's theme and direction, and cannot be styled for RTL."""
    s = (SRC / "integrations/IntegrationsPanel.tsx").read_text()
    assert "window.confirm(" not in s
    assert "<ConfirmDialog" in s
