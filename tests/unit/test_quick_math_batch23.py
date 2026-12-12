import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import quick_answers as q  # noqa: E402


def test_special_math_answers():
    assert q.answer("sqrt of 144") == "sqrt(144) = 12"
    assert q.answer("جذر 144") == "sqrt(144) = 12"
    assert q.answer("factorial of 5") == "5! = 120"
    assert q.answer("5 مضروب") == "5! = 120"
    assert q.answer("2 to the power 8") == "2 ^ 8 = 256"
    assert q.answer("what's 20 percent of 50") == "20% of 50 = 10"


def test_special_math_limits():
    assert q.answer("sqrt of -4") is None
    assert q.answer("factorial of 500") is None
    assert q.answer("9 to the power 500") is None


def test_wiki_titles_drop_articles_and_keep_names():
    assert q.route("what is the speed of light") == ("wiki.summary", {"title": "Speed of light"})
    assert q.route("what is a black hole") == ("wiki.summary", {"title": "Black hole"})
    assert q.route("who is Albert Einstein") == ("wiki.summary", {"title": "Albert Einstein"})
    assert q.route("who is albert einstein") == ("wiki.summary", {"title": "Albert Einstein"})


def test_superlatives_go_to_search_not_wiki():
    assert q.route("who is the richest man") is None
    assert q.route("what is the biggest country") is None
