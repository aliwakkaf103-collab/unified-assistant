import json
from functools import partial

import httpx
import pytest

from app import crossref_lookup as c, quick_answers

DOI = '10.1038/nature12373'


def fake(monkeypatch, status=200, data=None):
    real = httpx.Client
    called = []

    def send(req):
        called.append(req)
        return httpx.Response(status, content=json.dumps(data).encode())

    client = real(transport=httpx.MockTransport(send))
    monkeypatch.setattr(c.httpx, 'stream', partial(client.stream))
    monkeypatch.setattr(c, '_LAST', float('-inf'))
    return called


def test_explicit_only():
    assert c.parse_request('مرجع DOI https://doi.org/10.1038/NATURE12373') == {'doi': DOI, 'ar': True}
    for text in ('notes about DOI ' + DOI, 'DOI https://example.org/' + DOI, 'DOI ' + DOI + '?secret=1', 'DOI 10.1234/../x'):
        assert c.parse_request(text) is None


def test_quick_lookup(monkeypatch):
    calls = fake(monkeypatch, data={'message': {'DOI': DOI, 'title': ['A <i>research</i> title'], 'issued': {'date-parts': [[2013]]}}})
    out = quick_answers._provider_answer('مرجع DOI ' + DOI)
    assert 'A research title (2013)' in out and 'المصدر: Crossref' in out
    assert str(calls[0].url) == 'https://api.crossref.org/works/' + DOI
    assert calls[0].method == 'GET' and not calls[0].content


@pytest.mark.parametrize(('status', 'expected'), [(404, 'no record'), (429, 'busy'), (500, 'unavailable')])
def test_errors(monkeypatch, status, expected):
    calls = fake(monkeypatch, status=status)
    assert expected in quick_answers._provider_answer('DOI ' + DOI)
    if status == 429:
        assert 'busy' in quick_answers._provider_answer('DOI ' + DOI)
    assert len(calls) == 1


def test_wrong_identifier(monkeypatch):
    fake(monkeypatch, data={'message': {'DOI': '10.1038/wrong', 'title': ['wrong result']}})
    assert 'unavailable' in quick_answers._provider_answer('DOI ' + DOI)
