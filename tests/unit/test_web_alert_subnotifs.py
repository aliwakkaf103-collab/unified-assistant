from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_messages_are_announced():
    s = (SRC / "subscriber/SubscriberNotificationsCenter.tsx").read_text()
    assert '<p className="text-danger">' not in s and '<p className="text-success">' not in s
    assert 'role="alert"' in s
