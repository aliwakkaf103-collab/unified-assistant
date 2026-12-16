from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_unread_notifications_announced():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert 'className="sr-only">{t("unreadNotifSr")}' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("unreadNotifSr:") == 2
