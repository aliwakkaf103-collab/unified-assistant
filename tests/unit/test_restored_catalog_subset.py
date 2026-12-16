import pytest

from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus


@pytest.mark.parametrize('slug,phrase,fixture', [
    ('go-module-version', 'go module: example.com/module', {'Version':'v1.2.3','Time':'2026-12-10T00:00:00Z'}),
    ('homebrew-formula', 'brew formula: wget', {'name':'wget','versions':{'stable':'1.2.3'}}),
    ('hex-package', 'hex package: phoenix', {'name':'phoenix','releases':[{'version':'1.2.3'}]}),
    ('us-zipcode', 'us zip: 90210', {'post code':'90210','places':[{'place name':'Beverly Hills','state':'California'}]}),
    ('uk-postcode', 'uk postcode: SW1A1AA', {'status':200,'result':{'postcode':'SW1A 1AA','country':'England'}}),
    ('metacpan-release', 'cpan release: Mojolicious', {'archive':'Mojolicious-1.2.3.tar.gz','abstract':'A framework'}),
    ('datamuse-words', 'similar words: light', [{'word':'bright'}]),
])
def test_success_bad_response_and_wrong_allowlist(monkeypatch, slug, phrase, fixture):
    emitted=[]
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kw: emitted.append(args) or fixture)
    assert quick_answers._provider_answer(phrase, frozenset({'other-slug'})) is None
    assert emitted == []
    assert isinstance(quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({slug})), ProviderReply)
    assert len(emitted) == 1
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kw: {'malformed':True})
    assert isinstance(quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({slug})), ProviderStatus)
