import json

from app import verified_source_reply as v


def test_provenance_excludes_only_external_agent_text():
    metadata = [{'type':'grounding_source','kind':v.KIND,'label':'Crossref'}]
    raw = 'Synthetic provider title for history boundary test'
    for attachments in (metadata, json.dumps(metadata)):
        assert v.for_history({'sender_type':'agent','content':raw,'attachments':attachments}) == v.PLACEHOLDER
        assert v.for_history({'sender_type':'user','content':raw,'attachments':attachments}) == raw
    assert v.for_history({'sender_type':'agent','content':raw,'attachments':[]}) == raw


def test_provider_label_cannot_add_clickable_external_link():
    assert v.safe_provider_label('Title https://invalid.test/a \u202e here', 150) == 'Title [link omitted] here'


def test_new_routes_default_off(monkeypatch):
    from app import quick_answers
    monkeypatch.delenv('A30_PUBLIC_PROVIDER_LOOKUPS', raising=False)
    assert not v.lookups_enabled()
    monkeypatch.setattr(quick_answers, '_provider_answer', lambda _: 'local provider result')
    assert quick_answers.answer('x') != 'local provider result'
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_LOOKUPS', 'true')
    assert v.lookups_enabled()
    assert quick_answers.answer('x', enable_provider_lookups=True) == 'local provider result'


def test_ingress_allowlist_defaults_and_wildcard(monkeypatch):
    monkeypatch.delenv('A30_PUBLIC_PROVIDER_LOOKUPS', raising=False)
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_ALLOWLIST', 'pypi')
    assert v.provider_allowlist() == frozenset()
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_LOOKUPS', 'true')
    for raw in ('', '*', 'pypi,*', 'j'*2049):
        monkeypatch.setenv('A30_PUBLIC_PROVIDER_ALLOWLIST', raw)
        assert v.provider_allowlist() == frozenset()
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_ALLOWLIST', ' PYPI, crossref, pypi ')
    assert v.provider_allowlist() == frozenset({'pypi', 'crossref'})
