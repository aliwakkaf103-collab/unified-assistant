"""C06: subscriber notifications center structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_notifications_center_lists_and_marks_read():
    panel = (WEB / "subscriber" / "SubscriberNotificationsCenter.tsx").read_text()
    assert '"/notifications"' in panel
    assert "/read" in panel
    assert 'method: "POST"' in panel
    assert "read_at" in panel


def test_lane_c_registry_mounts_notifications_center():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberNotificationsCenter />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_notifications_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subNotificationsTitle", "subNotificationsEmpty", "subNotificationsUnread", "subNotificationsMarkRead"):
        assert translations.count(f"{key}:") == 2, key
