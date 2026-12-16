from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_soc_badges_localized():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    for f in ("a.status", "ev.severity", "r.severity", "inc.severity", "inc.status"):
        assert f">{{String({f})}}</Badge>" not in s
    assert "SOC_LABEL_KEYS" in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("sevCritical:") == 2 and t.count("socStatusClosed:") == 2
