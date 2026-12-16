from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src/subscriber"


def test_memory_search_input_has_accessible_name():
    s = (SRC / "SubscriberMemoryBrowser.tsx").read_text()
    assert 'aria-label={t("subMemorySearchPlaceholder")}' in s
