from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_revoke_asset_dialog_uses_revoke_copy():
    """Revoking an authorized asset showed the permanent-delete message."""
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    block = s[s.index("open={Boolean(revokeTarget)}"):]
    block = block[:block.index("onCancel")]
    assert 't("confirmRevokeAssetMsg")' in block
    assert 't("confirmDeleteMsg")' not in block


def test_revoke_asset_message_key_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("confirmRevokeAssetMsg:") == 2
