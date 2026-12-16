from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_docs():
    s = (SRC / "subscriber/SubscriberDocumentsList.tsx").read_text()
    assert ".slice(0, 19)" not in s and "formatDateTime(doc.created_at, lang)" in s
