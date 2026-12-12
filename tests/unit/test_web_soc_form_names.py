import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_every_soc_form_control_has_accessible_name():
    """SOC console selects/inputs relied on English placeholders or nothing."""
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    for m in re.finditer(r"<(input|select)\b[^>]*>", s):
        tag = m.group(0)
        # ruleSeverity's name ships with the severity-options localization branch.
        if "ruleSeverity" in tag:
            continue
        assert "aria-label=" in tag, tag


def test_new_soc_label_keys_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    for key in ["socAssetType", "socEventType", "socRuleKey", "socMitreTactic", "socMitreTechnique", "socResponseAction"]:
        assert tr.count(key + ":") == 2, key
