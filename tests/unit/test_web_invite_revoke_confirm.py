"""Revoking an invite code must go through the ConfirmDialog, not fire instantly.

Invite revocation is irreversible (the code dies for everyone); the danger
button previously posted /revoke on a single click.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "KnowledgeAndGovernanceScreens.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_revoke_gated_by_confirm_dialog():
    src = SRC.read_text(encoding="utf-8")
    assert "setRevokeInviteId(String(inv.id))" in src
    assert 'open={revokeInviteId !== null}' in src
    assert 't("confirmRevokeInviteMsg")' in src
    # no direct revoke call outside the dialog confirm handler
    assert src.count("/revoke`") == 1


def test_message_key_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\bconfirmRevokeInviteMsg:", t)) == 2
