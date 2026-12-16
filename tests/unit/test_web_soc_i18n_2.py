from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_admin_security_panels_use_soc_label_map():
    r = (SRC / "admin/security/RulesEditorPanel.tsx").read_text()
    b = (SRC / "admin/security/IncidentsBoard.tsx").read_text()
    assert "<Badge>{r.severity}</Badge>" not in r and "SOC_LABEL_KEYS" in r
    for raw in ("<Badge>{String(i.severity)}</Badge>", "<Badge>{String(i.status)}</Badge>", '.replace("{status}", s)'):
        assert raw not in b
    assert "socLabel(s)" in b
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("socStatusDetected:") == 2 and t.count("socStatusResolved:") == 2
