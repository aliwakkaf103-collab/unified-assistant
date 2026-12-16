"""C01: subscriber own-tasks overview panel structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_subscriber_tasks_panel_exists_and_fetches_tasks():
    panel = (WEB / "subscriber" / "SubscriberTasksPanel.tsx").read_text()
    assert "/tasks" in panel
    assert "apiFetch" in panel


def test_lane_c_registry_mounts_tasks_panel():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberTasksPanel />" in registry
    assert "CollapsibleSection" in registry
    assert "export function SubscriberPanels" in registry


def test_app_mounts_subscriber_panels_once():
    app = (WEB / "App.tsx").read_text()
    assert 'import("./subscriber")' in app
    assert app.count("<SubscriberPanels />") == 1
    assert '"mySpace"' in app
    assert "navMySpace" in (WEB / "screenTitle.ts").read_text()  # W31 moved the title map out of App.tsx


def test_translations_cover_subscriber_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("navMySpace", "subTasksTitle", "subTasksEmpty", "subTasksColStatus", "subRefresh"):
        # Each key must appear twice: once in the ar block, once in the en block.
        assert translations.count(f"{key}:") == 2, key
