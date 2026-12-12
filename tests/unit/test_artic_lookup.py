import pytest

from app import artic_lookup as art, quick_answers


@pytest.fixture(autouse=True)
def fresh_cache():
    art._record.cache_clear()
    yield
    art._record.cache_clear()


def test_dispatch_exact_fields_and_cache(monkeypatch):
    calls = []

    def fetch(url, params):
        calls.append((url, params))
        return {'data': {'id': 27992, 'title': 'Example https://example.test/x', 'artist_title': 'Artist',
                         'date_display': '1884', 'is_public_domain': True, 'description': 'DO NOT DISPLAY'}}

    monkeypatch.setattr(art.public_provider_http, 'get', fetch)
    first = quick_answers.answer('aic artwork: 27992', enable_provider_lookups=True)
    assert 'Example [link omitted] | Artist | 1884' in first and 'example.test' not in first and 'DO NOT DISPLAY' not in first
    assert 'المصدر' in art.lookup('قطعة معهد شيكاغو للفنون: 27992')
    assert calls == [('https://api.artic.edu/api/v1/artworks/27992', {'fields': 'id,title,artist_title,date_display,is_public_domain'})]
    assert art.lookup('aic artwork: 27992?extra') is None


@pytest.mark.parametrize('row', [{'id': 2, 'title': 'hold', 'is_public_domain': True},
                                  {'id': 1, 'title': 'hold', 'is_public_domain': False},
                                  {'id': 1, 'title': 'hold', 'is_public_domain': 1},
                                  {'id': 1, 'title': '', 'is_public_domain': True}])
def test_fail_closed(monkeypatch, row):
    monkeypatch.setattr(art.public_provider_http, 'get', lambda *_: {'data': row})
    assert 'could not be verified' in art.lookup('aic artwork: 1')
