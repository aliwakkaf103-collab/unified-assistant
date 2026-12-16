from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_invite_form_labelled_and_rows_wrap():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert 'aria-label={t("inviteNotePlaceholder")}' in s and 'aria-label={t("inviteMaxUses")}' in s
    i = s.index("key={String(inv.id)}")
    assert 'flexWrap: "wrap"' in s[i:i + 250] and "overflowWrap" in s[i:i + 400]
