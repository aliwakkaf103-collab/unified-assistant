from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_rules_editor_mitre_labels_localized():
    s = (SRC / "admin/security/RulesEditorPanel.tsx").read_text()
    assert 'aria-label="MITRE tactic"' not in s and "<th>MITRE</th>" not in s
    assert 't("ruleMitreTactic")' in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("ruleMitreTactic:") == 2
