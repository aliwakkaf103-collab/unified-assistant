from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_audit_table_localized():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "<th>Action</th>" not in s
    for h in ("Action", "Resource", "Outcome", "Time"):
        assert f'data-label="{h}"' not in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("auditColAction:") == 2
