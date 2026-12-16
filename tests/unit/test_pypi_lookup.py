from app import pypi_lookup as p, quick_answers


def test_only_exact_allowlisted_record(monkeypatch):
    row={'info':{'name':'pypdf','version':'5.0.0','author_email':'not part of result'}}
    monkeypatch.setattr(p.public_provider_http,'get',lambda *_:row)
    out=quick_answers.answer('pypi version: pypdf 5.0.0',enable_provider_lookups=True)
    assert 'https://pypi.org/project/pypdf/5.0.0/' in out and 'not part of result' not in out
    assert p.lookup('pypi version: unknown 5.0.0') is None
    row['info']['version']='4.0.0'
    assert 'could not be verified' in quick_answers.answer('pypi version: pypdf 5.0.0',enable_provider_lookups=True)
