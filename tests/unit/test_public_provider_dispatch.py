from app import quick_answers


def test_unrelated_text_does_not_call_new_provider(monkeypatch):
    import httpx

    def unexpected(*args, **kwargs):
        raise AssertionError('unexpected outbound call')

    monkeypatch.setattr(httpx,'get',unexpected)
    monkeypatch.setattr(httpx,'stream',unexpected)
    for text in ('Notes include DOI 10.1038/nature12373', 'Read this ISBN 9780140328721 later', 'archive item: ../notes', 'nws station: https://example.test/KSEA', 'met object https://example.test/436535'):
        assert quick_answers._provider_answer(text) is None


def test_disabled_provider_does_not_call_dispatch(monkeypatch):
    calls=[]
    monkeypatch.setattr(quick_answers,'_provider_answer',lambda text:calls.append(text))
    quick_answers.answer('DOI 10.1038/nature12373')
    assert calls == []


def test_explicit_allowlist_isolates_outbound_providers(monkeypatch):
    from app import crossref_lookup, pypi_lookup

    def forbidden(*args, **kw):
        raise AssertionError('disabled provider reached')

    monkeypatch.setattr(crossref_lookup, 'parse_request', forbidden)
    calls = []
    monkeypatch.setattr(pypi_lookup, 'lookup', lambda text: calls.append(text) or 'known result')
    allowed = frozenset({'pypi'})
    assert quick_answers._provider_answer('pypi version: httpx 1.2.3', allowed) == 'known result'
    assert quick_answers._provider_answer('pypi version: httpx 1.2.3', frozenset()) is None
    assert quick_answers._provider_answer('pypi version: httpx 1.2.3', frozenset({'not-a-provider'})) is None
    assert calls == ['pypi version: httpx 1.2.3']
