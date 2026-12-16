"""Language toggle buttons must expose pressed state to assistive tech.

Visual variant (primary/secondary) was the only indication of the active
language; aria-pressed makes the toggle state programmatic.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberProfileSettings.tsx"


def test_language_buttons_have_aria_pressed():
    src = SRC.read_text(encoding="utf-8")
    assert "aria-pressed={lang === l}" in src
