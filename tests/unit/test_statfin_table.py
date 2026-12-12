import pytest

from app import quick_answers, statfin_table as s


@pytest.fixture(autouse=True)
def clear():
    s._list.cache_clear()
    yield
    s._list.cache_clear()


def test_exact_title_topic_cache_and_no_observations(monkeypatch):
    calls = []
    row = {'id': '12dx.px', 'type': 't', 'text': 'Vital statistics and population', 'data': 'not shown'}
    monkeypatch.setattr(s.public_provider_http,'get',lambda u,p:calls.append((u,p)) or [row])
    r = quick_answers.answer('statfin table: synt 12dx.px', enable_provider_lookups=True, provider_allowlist=frozenset({'statfin-catalog'}))
    assert 'Vital statistics and population' in r and 'CC BY 4.0' in r and 'not shown' not in r
    assert 'Vital statistics' in s.lookup('جدول إحصاء فنلندي: SYNT 12DX.PX')
    assert not s.lookup('statfin table: unknown 12dx.px')
    assert not s.lookup('statfin table: synt 12dx.px/observations')
    assert calls == [(s._BASE + 'synt/', {})]


@pytest.mark.parametrize('rows', [[],[{'id':'12dx.px','type':'l','text':'folder'}],[{'id':'other','type':'t','text':'Other'}]])
def test_fail_closed(monkeypatch, rows):
    monkeypatch.setattr(s.public_provider_http,'get',lambda *a:rows)
    assert 'could not be verified' in s.lookup('statfin table: synt 12dx.px')
