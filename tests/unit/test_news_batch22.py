import sys
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

from app import live_tools, quick_answers as q, telegram_channel as tc  # noqa: E402

RSS = """<?xml version="1.0"?><rss><channel><title>x</title>
<item><title>First headline</title><link>http://www.bing.com/news/apiclick.aspx?ref=x&amp;url=https%3a%2f%2fwww.example.com%2fa</link><pubDate>Sun, 06 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Second headline</title><link>http://www.bing.com/news/apiclick.aspx?ref=x&amp;url=https%3a%2f%2fnews.test.org%2fb</link><pubDate>Sat, 05 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>first headline</title><link>https://dup.example/c</link></item>
<item><title>Bad scheme</title><link>javascript:alert(1)</link></item>
</channel></rss>"""


def test_parse_news_rss():
    rows = live_tools.parse_news_rss(RSS)
    assert [r["title"] for r in rows] == ["First headline", "Second headline"]
    assert rows[0]["source"] == "example.com" and rows[1]["source"] == "news.test.org"


def test_parse_refuses_entities():
    assert live_tools.parse_news_rss('<!DOCTYPE x [<!ENTITY a "b">]><rss/>') == []


def test_news_headlines_format_and_retry():
    live_tools._CACHE.clear()
    with mock.patch.object(live_tools, "_get", side_effect=["<rss><channel></channel></rss>", RSS]) as g:
        out = live_tools.news_headlines({"topic": "bitcoin"})
    assert g.call_count == 2 and "1. First headline (example.com" in out and "not verified" in out


def test_news_headlines_honest_when_empty():
    with mock.patch.object(live_tools, "_get", return_value="<rss><channel></channel></rss>"):
        assert "no reliable results" in live_tools.news_headlines({"topic": "zzz"})


def test_news_routes():
    assert q.route("اخبار سوريا") == ("news.headlines", {"topic": "سوريا"})
    assert q.route("latest news") == ("news.headlines", {"topic": ""})
    assert q.route("news about Syria") == ("news.headlines", {"topic": "syria"})
    assert q.route("شو اخبار اليوم") == ("news.headlines", {"topic": ""})
    assert q.route("what is the latest news about bitcoin")[1] == {"topic": "bitcoin"}


def test_news_command():
    with mock.patch.object(live_tools, "_get", return_value=RSS):
        assert "First headline" in tc.live_command("/news", "x")
