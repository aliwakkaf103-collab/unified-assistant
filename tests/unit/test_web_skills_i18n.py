from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_skills_card_localized():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "Integrations (${" not in s and "& Skills (" not in s
    assert "SKILL_STATUS_KEYS" in s and "<Badge>{String(s.approval_status)}</Badge>" not in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("skillsLabel:") == 2 and t.count("skillStatusApproved:") == 2
