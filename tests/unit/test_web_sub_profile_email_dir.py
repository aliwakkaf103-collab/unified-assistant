"""The profile email line needs an LTR-isolated email in the RTL UI.

An email address inside an RTL paragraph renders with scrambled label/email
ordering without <bdi dir="ltr">.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberProfileSettings.tsx"


def test_email_is_bidi_isolated():
    src = SRC.read_text(encoding="utf-8")
    assert '<bdi dir="ltr">{user.email}</bdi>' in src
