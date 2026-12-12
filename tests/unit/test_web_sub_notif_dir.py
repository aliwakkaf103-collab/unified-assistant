"""Notification title/body text must set its own direction.

Notification content can be Arabic or English regardless of the UI locale;
without dir="auto" mixed-direction items align against the page direction.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberNotificationsCenter.tsx"


def test_title_and_body_dir_auto():
    src = SRC.read_text(encoding="utf-8")
    assert 'dir="auto">{String(n.title' in src
    assert 'dir="auto">{String(n.body' in src
