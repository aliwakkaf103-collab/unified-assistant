import pytest

from app import iana_zone as i, quick_answers


@pytest.fixture(autouse=True)
def fresh_cache():
    i._table.cache_clear()
    yield
    i._table.cache_clear()


def test_fixed_url_canonical_exact_case_and_cache(monkeypatch):
    calls = []
    body = '# table\nSY\t+3330+03618\tAsia/Damascus\nDE,CH\t+4723+00832\tEurope/Zurich\tnot displayed\n'
    monkeypatch.setattr(i.public_provider_http, 'get', lambda *args, **kw: calls.append((args, kw)) or body)
    r = quick_answers.answer('iana zone: Asia/Damascus', enable_provider_lookups=True)
    assert 'Asia/Damascus | SY' in r and 'not a current UTC offset' in r
    assert 'Europe/Zurich | DE, CH' in i.lookup('منطقة IANA: Europe/Zurich')
    assert 'No exact' in i.lookup('iana zone: asia/damascus')
    assert i.lookup('iana zone: Asia/../Damascus') is None
    assert calls == [((i._URL, {}), {'text': True})]


@pytest.mark.parametrize('body', ['SY:Asia/Damascus', 'SY\tcoords\tAsia/Damascus\nSY\tcoords\tAsia/Damascus', 'too-big' * 5000])
def test_bad_data_fails_closed(monkeypatch, body):
    monkeypatch.setattr(i.public_provider_http, 'get', lambda *a, **kw: body)
    assert 'No exact' in i.lookup('iana zone: Asia/Damascus')
