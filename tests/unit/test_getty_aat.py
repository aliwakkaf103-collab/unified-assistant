import pytest

from app import getty_aat as g, quick_answers


@pytest.fixture(autouse=True)
def clean():
    g._label.cache_clear()
    yield
    g._label.cache_clear()


def item(**patch):
    return {'id': g._API + '300033618', 'type': 'Type', '_label': 'paintings (visual works)', 'identified_by': ['not displayed']} | patch


def test_aat_lookup_and_attribution(monkeypatch):
    calls = []
    monkeypatch.setattr(g.public_provider_http,'get',lambda u,p:calls.append((u,p)) or item())
    r = quick_answers.answer('getty aat: 300033618', enable_provider_lookups=True, provider_allowlist=frozenset({'getty-aat'}))
    assert 'paintings (visual works)' in r and 'consulted ' in r and 'CC0' in r and 'not displayed' not in r
    assert 'paintings' in g.lookup('مصطلح Getty AAT: 300033618')
    assert not g.lookup('getty aat: 300033618/related')
    assert calls == [(g._API + '300033618', {})]


@pytest.mark.parametrize('patch', [{'id': 'other'}, {'type':'Person'}, {'_label':''}])
def test_invalid_entity(monkeypatch, patch):
    monkeypatch.setattr(g.public_provider_http,'get',lambda *a:item(**patch))
    assert 'could not be verified' in g.lookup('getty aat: 300033618')
