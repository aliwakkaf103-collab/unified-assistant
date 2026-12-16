import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_greetings_answer_without_model():
    assert q.answer("مرحبا") == "أهلا فيك، كيف فيني ساعدك؟"
    assert q.answer("Hello") == "Hi, how can I help?"
    assert q.answer("السلام عليكم ورحمة الله").startswith("وعليكم السلام")
    assert q.answer("صباح الخير").startswith("صباح النور")
    assert q.answer("good morning") == "Good morning, how can I help?"


def test_thanks_and_bye_with_diacritics():
    assert q.answer("شكراً") == "على الرحب والسعة."
    assert q.answer("شكرا") == "على الرحب والسعة."
    assert q.answer("thank you") == "You're welcome."
    assert q.answer("مع السلامة") == "مع السلامة."
    assert q.answer("bye") == "Goodbye."


def test_anything_longer_goes_to_the_brain():
    for t in ["hi, set a reminder", "شكرا بس ذكرني بكرا", "hello world", "مرحبا شو الطقس", "thanks but cancel it"]:
        assert q.answer(t) is None, t
