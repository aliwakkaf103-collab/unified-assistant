"""Ported Korona voice-ask tests (bot-router cases stay with the channel port)."""
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR / "packages" / "voice") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "packages" / "voice"))

from voice.voice import spoken_clean, voice_ask  # noqa: E402


@pytest.mark.parametrize("text,asked,rest,read", [
    ("بصوتك شو الأخبار", True, "شو الأخبار", False),
    ("بصوتك كيف الطقس اليوم", True, "كيف الطقس اليوم", False),
    ("احكيلي بصوت عالي", True, "", True),
    ("اقرأها بصوت هادي", True, "", True),
    ("بصوتك في نشاز", False, "بصوتك في نشاز", False),
    ("بصوتك المهم", False, "بصوتك المهم", False),
    ("جاوبني بصوتك شو الطقس بدمشق", True, "جاوبني شو الطقس بدمشق", False),    ("جاوبني بصوتك شو الطقس بدمشق", True, "جاوبني شو الطقس بدمشق", False),
    ("قلي بالصوت شو أخبار الذهب", True, "قلي شو أخبار الذهب", False),
    ("احكيلي بصوتك قصة قصيرة", True, "احكيلي قصة قصيرة", False),
    ("اقرأها بصوتك", True, "", True),
    ("اقرأ لي الجواب", True, "", True),
    ("ابعتلي ردك صوتي", True, "", True),
    ("شو رأيك بالصوت الحلو", False, "شو رأيك بالصوت الحلو", False),
    ("غير صوتك", False, "غير صوتك", False),
    ("اقرأ الكتاب اللي عنا", False, "اقرأ الكتاب اللي عنا", False),
    ("كيفك", False, "كيفك", False),
])
def test_voice_ask(text, asked, rest, read):
    assert voice_ask(text) == (asked, rest, read)


def test_spoken_clean_drops_sources_links_markers():
    t = "الذهب ارتفع [1] [2] هلق https://a.b/c\n\nالمصادر:\n[1] T - https://x.y"
    assert spoken_clean(t) == "الذهب ارتفع هلق"


