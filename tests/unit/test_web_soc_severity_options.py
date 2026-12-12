from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_severity_options_localized():
    """The rule-severity dropdown showed raw English values in the Arabic UI
    while severity badges elsewhere are already localized."""
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    assert '<option value="low">low</option>' not in s
    assert "socLabel(sev)" in s


def test_severity_select_has_accessible_name():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    assert 'aria-label={t("socRuleSeverity")}' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("socRuleSeverity:") == 2
