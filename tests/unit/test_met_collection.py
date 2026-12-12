from app import met_collection as m, quick_answers


def test_exact_public_domain_object(monkeypatch):
    monkeypatch.setattr(m.public_provider_http, 'get', lambda *_: {'objectID':436535,'isPublicDomain':True,'title':'Wheat Field','artistDisplayName':'Vincent van Gogh','objectURL':'https://bad.invalid/'})
    out=quick_answers._provider_answer('قطعة متحف المتروبوليتان: 436535')
    assert 'Wheat Field' in out and 'Vincent van Gogh' in out and 'bad.invalid' not in out
    assert 'https://www.metmuseum.org/art/collection/search/436535' in out


def test_reject_mismatch_or_non_public(monkeypatch):
    for row in ({'objectID':5,'isPublicDomain':True},{'objectID':436535,'isPublicDomain':False}):
        monkeypatch.setattr(m.public_provider_http,'get',lambda *_, r=row:r)
        assert 'could not be verified' in quick_answers._provider_answer('met object 436535')
