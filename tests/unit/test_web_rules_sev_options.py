from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_rules_editor_severity_options_localized():
    s = (SRC / "admin/security/RulesEditorPanel.tsx").read_text()
    i = s.index("SEVERITIES.map")
    seg = s[i:i + 250]
    assert "SOC_LABEL_KEYS[s]" in seg and "{s}\n" not in seg
