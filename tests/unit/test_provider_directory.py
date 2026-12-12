from app import quick_answers
from app import provider_directory as d
from app.verified_source_reply import ProviderReply


def test_only_enabled_examples_and_no_outbound(monkeypatch):
    def forbidden(*args):
        raise AssertionError('directory should not contact a provider')
    monkeypatch.setattr(quick_answers, '_provider_answer', forbidden)
    r = quick_answers.answer('public source examples',enable_provider_lookups=True,provider_allowlist=frozenset({'france-commune','nasa-power-solar'}))
    assert 'fr commune: 69123' in r and 'solar history: damascus 2024-05' in r
    assert 'frankfurter' not in r and 'Crossref' not in r
    assert not isinstance(r,ProviderReply)


def test_disabled_empty_and_unlisted():
    settings = frozenset({'france-commune'})
    assert 'No public-source' in d.lookup('public source examples',False,settings)
    assert 'No public-source' in d.lookup('public source examples',True,frozenset())
    assert 'No examples' in d.lookup('public source examples',True,frozenset({'unlisted'}))
    assert 'بلدية فرنسية: 69123' in d.lookup('أمثلة مصادر عامة؟',True,settings)
    assert d.lookup('show me what public data means',True,settings) is None
