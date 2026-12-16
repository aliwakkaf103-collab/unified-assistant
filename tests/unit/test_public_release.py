from app import public_release as p, quick_answers


def test_public_catalog_explicit_no_release_notes(monkeypatch):
    row={'tag_name':'v18.3.1','draft':False,'name':'18.3.1','html_url':'https://github.com/react/react/releases/tag/v18.3.1','body':'Not part of the result'}
    monkeypatch.setattr(p.public_provider_http,'get',lambda *_:row)
    result=quick_answers.answer('public release: react v18.3.1',enable_provider_lookups=True)
    assert result.provider == 'GitHub public releases' and 'Not part' not in result
    assert p.lookup('public release: private-org/repo v1.2.3') is None
    row['html_url']='https://other.test/react/react/releases/tag/v18.3.1'
    assert 'could not be verified' in quick_answers.answer('public release: react v18.3.1',enable_provider_lookups=True)
