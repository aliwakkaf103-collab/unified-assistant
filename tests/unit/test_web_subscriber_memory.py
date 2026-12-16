"""C03: subscriber memory browser structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_memory_browser_exists_and_queries_memory_search():
    panel = (WEB / "subscriber" / "SubscriberMemoryBrowser.tsx").read_text()
    assert "/memory/search" in panel
    assert "encodeURIComponent" in panel


def test_lane_c_registry_mounts_memory_browser():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberMemoryBrowser />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_memory_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in (
        "subMemoryTitle",
        "subMemorySearchPlaceholder",
        "subMemorySearch",
        "subMemoryEmpty",
        "subMemoryColSubject",
        "subMemoryColType",
        "subMemoryColContent",
        "subMemoryColStatus",
        "subMemoryColConfidence",
    ):
        assert translations.count(f"{key}:") == 2, key
