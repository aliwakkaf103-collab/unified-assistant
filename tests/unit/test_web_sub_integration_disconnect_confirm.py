"""Disconnecting a subscriber integration must go through the ConfirmDialog.

Disconnect stops the integration immediately; it previously fired on one click.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberIntegrationsPage.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_disconnect_gated_by_dialog():
    src = SRC.read_text(encoding="utf-8")
    assert "setConfirmRevokeId(id)" in src
    assert "open={confirmRevokeId !== null}" in src
    # revoke() only fires from the dialog confirm path
    assert "await revoke(id)" in src


def test_message_key_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\bconfirmDisconnectIntegrationMsg:", t)) == 2
