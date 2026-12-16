from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_subscriber_memory_search_labelled():
    s = (SRC / "subscriber/SubscriberMemoryBrowser.tsx").read_text()
    assert 'aria-label={t("subMemorySearchPlaceholder")}' in s
