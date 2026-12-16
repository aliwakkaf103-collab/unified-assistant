from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_rule_form_labelled_and_severity_options_localized():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    for raw in ('placeholder="rule_key"', 'placeholder="Tactic"', 'placeholder="Technique"', '<option value="high">high</option>'):
        assert raw not in s
    for k in ("socRuleKeyLabel", "socTacticLabel", "socTechniqueLabel", "socRuleName"):  # socRuleSeverity select is owned by b4/soc-severity-options-i18n (uses socRuleSeverity)
        assert f'aria-label={{t("{k}")}}' in s
