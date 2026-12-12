from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_asset_form_labelled():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    for k in ("socAssetTypeLabel", "socAssetIdentifier", "socAssetDisplayName", "socAuthProof"):
        assert f'aria-label={{t("{k}")}}' in s
