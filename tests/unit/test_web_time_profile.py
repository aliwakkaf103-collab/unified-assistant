from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_profile():
    s = (SRC / "subscriber/SubscriberProfileSettings.tsx").read_text()
    assert 'String(user.created_at || "").slice(0, 10)' not in s and "formatDate(user.created_at, lang)" in s
